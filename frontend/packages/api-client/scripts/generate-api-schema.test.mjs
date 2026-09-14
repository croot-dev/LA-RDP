import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { readFile, readdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import { test } from "node:test";

const exec = promisify(execFile);
const directory = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
);
async function snapshot() {
  const names = [
    "schema.d.ts",
    ...(await readdir(path.join(directory, "generated"))).map(
      (name) => `generated/${name}`,
    ),
  ];
  return Promise.all(
    names
      .sort()
      .map(async (name) => [
        name,
        await readFile(path.join(directory, name), "utf8"),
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
  const before = await snapshot();
  await assert.rejects(
    exec(process.execPath, ["scripts/generate-api-schema.mjs"], {
      cwd: directory,
      env: {
        ...process.env,
        CODEGEN_PYTHON_CONNECTOR: path.join(directory, "missing-codegen-python"),
      },
    }),
  );
  assert.deepEqual(await snapshot(), before);
});
