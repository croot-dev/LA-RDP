import { describe, expect, it } from "vitest";

import type { ConnectionRow } from "@/lib/api/connections";

import {
  configFromDraft,
  createFromDraft,
  createRequestGuard,
  draftFromRow,
  emptyConnectionDraft,
  resetDraftForDirection,
  resetDraftForType,
  testPlanFor,
  updateFromDraft,
  validateConnectionDraft,
} from "./connection-form";

const filled = {
  ...emptyConnectionDraft(),
  name: "영업 DW",
  host: "dw.local",
  username: "reader",
  password: "secret",
  path: "sales",
};

/** 저장된 Connection. `config` 는 postgres 키로 채운다. */
function savedRow(overrides: Partial<ConnectionRow> = {}): ConnectionRow {
  return {
    connection_id: 7,
    direction_type: "source",
    name: "영업 DW",
    connection_type: "postgres",
    config: { host: "dw.local", port: 5432, username: "reader", database: "sales", is_ssl: true },
    description: "",
    status: "ok",
    info_primary: "dw.local:5432",
    info_secondary: "sales",
    last_tested_at: null,
    last_latency_ms: null,
    last_error: null,
    created_at: "",
    updated_at: "",
    ...overrides,
  };
}

describe("draft defaults", () => {
  it("starts Source registration on PostgreSQL with its conventional port", () => {
    expect(emptyConnectionDraft()).toMatchObject({
      direction_type: "source",
      connection_type: "postgres",
      port: "5432",
    });
  });

  // Destination 은 지금 FTP 만 지원한다.
  it("starts Destination registration on FTP", () => {
    expect(emptyConnectionDraft("destination")).toMatchObject({
      direction_type: "destination",
      connection_type: "ftp",
      port: "21",
    });
  });

  it("switches the port and clears the path when the type changes", () => {
    expect(resetDraftForType(emptyConnectionDraft(), "ftp")).toMatchObject({
      connection_type: "ftp",
      port: "21",
      path: "",
    });
  });

  it("drops an unsupported type when switching to Destination", () => {
    expect(resetDraftForDirection(filled, "destination")).toMatchObject({
      name: filled.name,
      connection_type: "ftp",
      port: "21",
      path: "",
    });
  });

  it("keeps a supported type when switching direction", () => {
    const draft = { ...filled, connection_type: "ftp" as const, port: "2121", path: "/out" };

    expect(resetDraftForDirection(draft, "destination")).toEqual({
      ...draft,
      direction_type: "destination",
    });
  });

  it("restores a draft from a saved connection without its password", () => {
    const draft = draftFromRow(savedRow({ direction_type: "destination", config: { is_ssl: false } }));

    expect(draft).toMatchObject({ direction_type: "destination", ssl: false, password: "" });
  });
});

describe("validation", () => {
  it("rejects missing required values and an invalid port", () => {
    expect(validateConnectionDraft({ ...emptyConnectionDraft(), port: "70000" })).toEqual({
      name: "Connection 명을 입력해 주세요.",
      host: "호스트를 입력해 주세요.",
      port: "포트는 1~65535 사이여야 합니다.",
      username: "사용자명을 입력해 주세요.",
      password: "비밀번호를 입력해 주세요.",
      path: "데이터베이스명을 입력해 주세요.",
    });
  });

  it("asks FTP for a base path instead of a database name", () => {
    const draft = { ...emptyConnectionDraft(), connection_type: "ftp" as const, path: "" };

    expect(validateConnectionDraft(draft).path).toBe("시작 경로를 입력해 주세요.");
  });

  it("rejects a type the chosen direction does not support", () => {
    expect(
      validateConnectionDraft({ ...filled, direction_type: "destination" }).connection_type,
    ).toBeDefined();
  });
});

// 커넥터는 유형마다 config 키가 다르다. postgres 는 database·is_ssl, ftp 는 base_path·is_passive.
describe("request bodies", () => {
  it("builds the PostgreSQL config with its own keys", () => {
    expect(configFromDraft(filled)).toEqual({
      host: "dw.local",
      port: 5432,
      username: "reader",
      database: "sales",
      is_ssl: true,
    });
  });

  it("builds the FTP config with its own keys", () => {
    const draft = { ...filled, connection_type: "ftp" as const, port: "21", path: "/incoming" };

    expect(configFromDraft(draft)).toEqual({
      host: "dw.local",
      port: 21,
      username: "reader",
      base_path: "/incoming",
      is_passive: true,
    });
  });

  // 비밀번호는 config 가 아니라 요청 본문의 secret 으로 간다.
  it("sends the password as a separate secret and keeps the direction", () => {
    const body = createFromDraft({ ...filled, direction_type: "destination" });

    expect(body.secret).toBe("secret");
    expect(body.config).not.toHaveProperty("password");
    expect(body.direction_type).toBe("destination");
  });

  it("sends a name-only patch without touching the saved endpoint", () => {
    const saved = savedRow();

    expect(updateFromDraft({ ...draftFromRow(saved), name: "새 이름" }, saved)).toEqual({
      name: "새 이름",
    });
  });

  it("sends only a new secret when the endpoint is unchanged", () => {
    const saved = savedRow();

    expect(updateFromDraft({ ...draftFromRow(saved), password: "new" }, saved)).toEqual({
      name: saved.name,
      secret: "new",
    });
  });

  // 폼이 모르는 키(schema 등)를 빠뜨리면 수정 한 번에 서버 설정이 사라진다.
  it("preserves config fields outside the form when the endpoint changes", () => {
    const saved = savedRow({
      config: { host: "dw.local", port: 5432, username: "reader", database: "sales", schema: "rp" },
    });
    const input = updateFromDraft({ ...draftFromRow(saved), host: "new.local" }, saved);

    expect(input.config).toMatchObject({ host: "new.local", schema: "rp" });
    expect(input).not.toHaveProperty("direction_type");
    expect(input).not.toHaveProperty("connection_type");
  });
});

// 커넥터에는 `고친 config + 저장된 secret` 경로가 없다. 그래서 무엇을 시험할지 셋으로 가른다.
describe("test plan", () => {
  it("uses the typed values when registering", () => {
    expect(testPlanFor(filled, null)).toBe("unsaved");
  });

  it("uses the typed values whenever a password was entered", () => {
    const saved = savedRow();
    const draft = { ...draftFromRow(saved), host: "moved.local", password: "new-secret" };

    expect(testPlanFor(draft, saved)).toBe("unsaved");
  });

  it.each([
    ["host", { host: "moved.local" }],
    ["port", { port: "5433" }],
    ["ssl", { ssl: false }],
    ["type", { connection_type: "ftp" as const }],
  ])("asks for the password when the %s changed", (_label, change) => {
    const saved = savedRow();

    expect(testPlanFor({ ...draftFromRow(saved), ...change }, saved)).toBe("needs-password");
  });

  it("falls back to the saved values only when nothing about the connection changed", () => {
    const saved = savedRow();

    expect(testPlanFor({ ...draftFromRow(saved), name: "이름만 바꿈" }, saved)).toBe("saved");
  });
});

it("invalidates a pending request when a newer form session starts", () => {
  const guard = createRequestGuard();
  const pending = guard.begin();

  guard.invalidate();

  expect(guard.isCurrent(pending)).toBe(false);
  expect(guard.isCurrent(guard.begin())).toBe(true);
});
