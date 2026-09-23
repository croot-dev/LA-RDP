import { describe, expect, it } from "vitest";

import { formForType } from "./index";

describe("connection type forms", () => {
  it.each(["postgres", "ftp", "jira"])("gives %s its own connect form", (type) => {
    expect(formForType(type)?.connect).toBeTypeOf("function");
  });

  // FTP 는 시작 경로가 접속 정보라 따로 받을 수집 범위가 없다.
  it.each([
    ["postgres", true],
    ["jira", true],
    ["ftp", false],
  ] as const)("gives %s a collect form: %s", (type, expected) => {
    expect(formForType(type)?.collect !== undefined).toBe(expected);
  });

  // 서버가 화면보다 먼저 유형을 늘릴 수 있다. 그때 화면이 깨지는 대신 기본 정보만 그린다.
  it("has no form for an unknown type", () => {
    expect(formForType("mysql")).toBeUndefined();
  });
});
