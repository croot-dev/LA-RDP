import { describe, expect, it } from "vitest";

import {
  configFromDraft,
  connectConfigFromDraft,
  createFromDraft,
  createRequestGuard,
  emptyConnectionDraft,
  isCollectionField,
  optionConfigFromDraft,
  resetDraftForDirection,
  resetDraftForType,
  validateConnectionDraft,
} from "./form";

const filled = {
  ...emptyConnectionDraft(),
  name: "영업 DW",
  host: "dw.local",
  username: "reader",
  password: "secret",
  path: "sales",
};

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

  // 연결 테스트에는 수집 범위가 필요 없다. 아직 못 넣은 값을 시험 전에 요구하지 않는다.
  it("skips the collection scope when only the endpoint matters", () => {
    const draft = { ...filled, schema_name: "" };

    expect(validateConnectionDraft(draft, { skipCollection: true }).schema_name).toBeUndefined();
    expect(validateConnectionDraft(draft).schema_name).toBe("스키마명을 입력해 주세요.");
  });

  // 데이터베이스명과 시작 경로는 붙을 대상이라 수집 범위와 함께 미룰 수 없다.
  it.each([
    ["postgres", "데이터베이스명을 입력해 주세요."],
    ["ftp", "시작 경로를 입력해 주세요."],
  ] as const)("still requires the %s endpoint target", (type, message) => {
    const draft = { ...filled, connection_type: type, path: "", schema_name: "" };

    expect(validateConnectionDraft(draft, { skipCollection: true }).path).toBe(message);
  });

  // 커넥션 하나가 프로젝트 하나를 조회한다. 경로·스키마는 Jira 에 없는 개념이다.
  it("asks Jira for a project instead of a path", () => {
    const draft = { ...filled, connection_type: "jira" as const, path: "", project: "" };
    const errors = validateConnectionDraft(draft);

    expect(errors.project).toBe("프로젝트를 선택해 주세요.");
    expect(errors.path).toBeUndefined();
    expect(errors.schema_name).toBeUndefined();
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
      schema_name: "public",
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

  // 커넥터의 JiraConfig 는 extra="forbid" 다. database 나 base_path 가 섞이면 422 다.
  it("builds the Jira config with its own keys", () => {
    const draft = {
      ...filled,
      connection_type: "jira" as const,
      port: "443",
      context_path: "/jira",
      ssl: true,
      verify_ssl: true,
      project: "XM",
      statuses: ["Open", "In Progress"],
    };

    expect(configFromDraft(draft)).toEqual({
      host: "dw.local",
      port: 443,
      username: "reader",
      context_path: "/jira",
      is_ssl: true,
      verify_ssl: true,
      project: "XM",
      statuses: ["Open", "In Progress"],
    });
  });

  // 프로젝트를 고르기 전에도 부르므로 아직 정해지지 않은 값을 싣지 않는다.
  it("omits the project when asking for the project list", () => {
    const draft = { ...filled, connection_type: "jira" as const, project: "XM" };

    expect(optionConfigFromDraft(draft, "project")).not.toHaveProperty("project");
    expect(optionConfigFromDraft(draft, "statuses")).toMatchObject({ project: "XM" });
  });

  // 수집 범위를 고쳤다고 연결 시험 결과를 버리면, 그 값을 넣으려고 연 절이 입력하는
  // 순간 닫힌다. 반대로 접속 정보는 버려야 다른 서버의 결과가 남지 않는다.
  it.each([
    ["jira", "project", true],
    ["jira", "statuses", true],
    ["jira", "host", false],
    ["postgres", "schema_name", true],
    ["postgres", "database", false],
    // FTP 의 시작 경로는 붙을 대상이라 고치면 다시 시험해야 한다.
    ["ftp", "base_path", false],
  ] as const)("treats %s %s as a collection field: %s", (type, field, expected) => {
    expect(isCollectionField(type, field)).toBe(expected);
  });

  // 수집 범위는 붙는 데 필요 없다. 보내면 커넥터가 필수 항목으로 검사해 거절한다.
  // 붙을 대상인 database·base_path 는 남는다.
  it.each([
    ["jira", ["project", "statuses"], []],
    ["ftp", [], ["base_path"]],
    ["postgres", ["schema_name"], ["database"]],
  ] as const)("drops the collection scope from the %s probe", (type, dropped, kept) => {
    const config = connectConfigFromDraft({
      ...filled,
      connection_type: type,
      project: "XM",
      statuses: ["Open"],
    });

    for (const key of dropped) expect(config).not.toHaveProperty(key);
    for (const key of kept) expect(config).toHaveProperty(key);
    expect(config).toMatchObject({ host: "dw.local", username: "reader" });
  });

  // 비밀번호는 config 가 아니라 요청 본문의 secret 으로 간다.
  it("sends the password as a separate secret and keeps the direction", () => {
    const body = createFromDraft({ ...filled, direction_type: "destination" });

    expect(body.secret).toBe("secret");
    expect(body.config).not.toHaveProperty("password");
    expect(body.direction_type).toBe("destination");
  });

});

it("invalidates a pending request when a newer form session starts", () => {
  const guard = createRequestGuard();
  const pending = guard.begin();

  guard.invalidate();

  expect(guard.isCurrent(pending)).toBe(false);
  expect(guard.isCurrent(guard.begin())).toBe(true);
});

it("trims the PostgreSQL schema name before sending it", () => {
  expect(createFromDraft({ ...filled, schema_name: " sales " }).config).toMatchObject({
    schema_name: "sales",
  });
});

it("rejects blank PostgreSQL schemas without requiring them for FTP", () => {
  expect(validateConnectionDraft({ ...filled, schema_name: " " }).schema_name).toBeDefined();
  expect(
    validateConnectionDraft({ ...filled, connection_type: "ftp", schema_name: "" }).schema_name,
  ).toBeUndefined();
});
