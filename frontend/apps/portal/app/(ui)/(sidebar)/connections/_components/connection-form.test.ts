import { describe, expect, it } from "vitest";

import {
  connectionChanged,
  createRequestGuard,
  testPlanFor,
  createFromDraft,
  draftFromRow,
  emptyConnectionDraft,
  configFromDraft,
  resetDraftForType,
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

describe("connection form model", () => {
  it("starts on PostgreSQL with its conventional port", () => {
    const draft = emptyConnectionDraft();

    expect(draft.connection_type).toBe("postgres");
    expect(draft.port).toBe("5432");
  });

  it("switches the port when FTP is selected", () => {
    expect(resetDraftForType(emptyConnectionDraft(), "ftp")).toMatchObject({
      connection_type: "ftp",
      port: "21",
      path: "",
    });
  });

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

  // 커넥터는 유형마다 config 키가 다르다. postgres 는 database·is_ssl, ftp 는 base_path·is_passive.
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
  it("sends the password as a separate secret", () => {
    const body = createFromDraft(filled);

    expect(body.secret).toBe("secret");
    expect(body.config).not.toHaveProperty("password");
    expect(body.name).toBe("영업 DW");
  });

  it("omits the secret when editing without a new password", () => {
    const body = updateFromDraft({ ...filled, password: "" });

    expect(body).not.toHaveProperty("secret");
    expect(body.name).toBe("영업 DW");
  });

  it("restores a draft from a saved connection without its password", () => {
    const draft = draftFromRow({
      connection_id: 7,
      name: "영업 DW",
      connection_type: "postgres",
      config: {
        host: "dw.local",
        port: 5432,
        username: "reader",
        database: "sales",
        is_ssl: false,
      },
      description: "",
      status: "ok",
      info_primary: "dw.local:5432",
      info_secondary: "sales",
      last_tested_at: null,
      last_latency_ms: null,
      last_error: null,
      created_at: "",
      updated_at: "",
    });

    expect(draft).toMatchObject({
      name: "영업 DW",
      host: "dw.local",
      port: "5432",
      username: "reader",
      path: "sales",
      ssl: false,
      password: "",
    });
  });

  it("invalidates a pending request when a newer form session starts", () => {
    const guard = createRequestGuard();
    const pending = guard.begin();

    guard.invalidate();

    expect(guard.isCurrent(pending)).toBe(false);
    expect(guard.isCurrent(guard.begin())).toBe(true);
  });

  // 커넥터에는 `고친 config + 저장된 secret` 경로가 없다. 그래서 무엇을 시험할지
  // 셋 중 하나로 가른다.
  describe("test plan", () => {
    const saved = {
      connection_id: 7,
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
    } as const;

    it("uses the typed values when registering", () => {
      expect(testPlanFor(filled, null)).toBe("unsaved");
    });

    it("uses the typed values whenever a password was entered", () => {
      const draft = { ...draftFromRow(saved), host: "moved.local", password: "new-secret" };

      expect(testPlanFor(draft, saved)).toBe("unsaved");
    });

    it("asks for the password when the connection details changed", () => {
      const draft = { ...draftFromRow(saved), host: "moved.local" };

      expect(testPlanFor(draft, saved)).toBe("needs-password");
    });

    it("falls back to the saved values only when nothing about the connection changed", () => {
      const draft = { ...draftFromRow(saved), name: "이름만 바꿈" };

      expect(testPlanFor(draft, saved)).toBe("saved");
    });
  });

  // 접속 정보가 바뀌었으면 연결 테스트를 통과해야 저장할 수 있다. 이름·설명만 바꾼
  // 경우까지 막으면 이름 오타 하나 고치는 데 시험을 강요하게 된다.
  describe("connection changed", () => {
    const saved = {
      connection_id: 7,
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
    } as const;

    it("treats a new connection as changed", () => {
      expect(connectionChanged(filled, null)).toBe(true);
    });

    it("ignores a name-only edit", () => {
      const draft = { ...draftFromRow(saved), name: "이름만 바꿈" };

      expect(connectionChanged(draft, saved)).toBe(false);
    });

    it("catches a host change", () => {
      expect(connectionChanged({ ...draftFromRow(saved), host: "moved.local" }, saved)).toBe(true);
    });

    it("catches a port change", () => {
      expect(connectionChanged({ ...draftFromRow(saved), port: "5433" }, saved)).toBe(true);
    });

    it("catches an ssl toggle", () => {
      expect(connectionChanged({ ...draftFromRow(saved), ssl: false }, saved)).toBe(true);
    });

    it("counts a new password as a connection change", () => {
      const draft = { ...draftFromRow(saved), password: "new-secret" };

      expect(connectionChanged(draft, saved)).toBe(true);
    });

    it("catches a type change", () => {
      const draft = { ...draftFromRow(saved), connection_type: "ftp" as const };

      expect(connectionChanged(draft, saved)).toBe(true);
    });
  });
});
