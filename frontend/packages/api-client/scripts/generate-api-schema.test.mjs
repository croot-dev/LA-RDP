import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import {
  cp,
  mkdir,
  mkdtemp,
  readFile,
  readdir,
  realpath,
  rm,
  symlink,
} from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { test } from "node:test";

const exec = promisify(execFile);
const directory = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
);
const repo = path.resolve(directory, "../../..");
async function snapshot(root = directory) {
  const names = [
    "schema.d.ts",
    ...(await readdir(path.join(root, "generated"))).map(
      (name) => `generated/${name}`,
    ),
  ];
  return Promise.all(
    names
      .sort()
      .map(async (name) => [
        name,
        await readFile(path.join(root, name), "utf8"),
      ]),
  );
}

test("check mode reproduces committed types without writing", async () => {
  const before = await snapshot();
  await exec(process.execPath, ["scripts/generate-api-schema.mjs", "--check"], {
    cwd: directory,
  });
  assert.deepEqual(await snapshot(), before);
});

test("failed extraction leaves all generated files intact", async () => {
  // app-api 는 추출되고 connector 에서 실패하는 저장소. 루트 .venv 도 없음
  const fake = await mkdtemp(path.join(tmpdir(), "ardp-codegen-test-"));
  try {
    const client = path.join(fake, "frontend/packages/api-client");
    await mkdir(path.join(fake, "backend"), { recursive: true });
    await symlink(
      path.join(repo, "tools"),
      path.join(fake, "tools"),
      "junction",
    );
    await symlink(
      path.join(repo, "backend/ardp-app-api"),
      path.join(fake, "backend/ardp-app-api"),
      "junction",
    );
    for (const name of ["scripts", "generated", "schema.d.ts"])
      await cp(path.join(directory, name), path.join(client, name), {
        recursive: true,
      });
    // pnpm 의 상대 링크가 임시 저장소 기준으로 풀리지 않도록 실제 패키지를 연결한다.
    await mkdir(path.join(client, "node_modules"));
    await symlink(
      await realpath(path.join(directory, "node_modules/openapi-typescript")),
      path.join(client, "node_modules/openapi-typescript"),
      "junction",
    );
    const before = await snapshot(client);
    const failure = await exec(
      process.execPath,
      ["scripts/generate-api-schema.mjs"],
      {
        cwd: client,
      },
    ).then(
      () => assert.fail("connector 환경 없이 성공"),
      (error) => error,
    );
    assert.match(failure.stdout, /^app-api: \d+ paths/m);
    assert.match(failure.stderr, /connector: Python 환경 없음/);
    assert.deepEqual(await snapshot(client), before);
  } finally {
    await rm(fake, { recursive: true, force: true });
  }
});
