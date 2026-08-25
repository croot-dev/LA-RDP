import { describe, expect, it } from "vitest";

import {
  emptyConnectionDraft,
  createRequestGuard,
  inputFromDraft,
  resetDraftForType,
  validateConnectionDraft,
} from "./connection-form";

describe("connection form model", () => {
  it("starts PostgreSQL with its conventional port and SSL enabled", () => {
    expect(emptyConnectionDraft()).toEqual({
      connection_name: "",
      connection_type: "postgresql",
      host: "",
      port: "5432",
      username: "",
      password: "",
      default_path: "",
      ssl: true,
      passive: true,
    });
  });

  it("changes only type-specific values when FTP is selected", () => {
    const current = { ...emptyConnectionDraft(), connection_name: "문서함", host: "files.local" };

    expect(resetDraftForType(current, "ftp")).toMatchObject({
      connection_name: "문서함",
      host: "files.local",
      connection_type: "ftp",
      port: "21",
      default_path: "",
    });
  });

  it("rejects missing required values and an invalid port", () => {
    expect(validateConnectionDraft({ ...emptyConnectionDraft(), port: "70000" })).toEqual({
      connection_name: "Connection 명을 입력해 주세요.",
      host: "호스트를 입력해 주세요.",
      port: "포트는 1~65535 사이여야 합니다.",
      username: "사용자명을 입력해 주세요.",
      password: "비밀번호를 입력해 주세요.",
      default_path: "데이터베이스명을 입력해 주세요.",
    });
  });

  it("builds PostgreSQL input with type-specific config", () => {
    const input = inputFromDraft({
      ...emptyConnectionDraft(),
      connection_name: "영업 DW",
      host: "dw.local",
      username: "reader",
      password: "secret",
      default_path: "sales",
    });

    expect(input).toEqual({
      connection_name: "영업 DW",
      connection_type: "postgresql",
      host: "dw.local",
      port: 5432,
      username: "reader",
      password: "secret",
      default_path: "sales",
      config: { sslmode: "require" },
    });
  });

  it("does not ask FTP for a start path", () => {
    const draft = {
      ...emptyConnectionDraft(),
      connection_type: "ftp" as const,
      port: "21",
      connection_name: "문서함",
      host: "files.local",
      username: "docbot",
      password: "secret",
    };

    expect(validateConnectionDraft(draft)).toEqual({});
  });

  it("builds FTP input with an empty path", () => {
    const input = inputFromDraft({
      ...emptyConnectionDraft(),
      connection_type: "ftp",
      port: "21",
      connection_name: "문서함",
      host: "files.local",
      username: "docbot",
      password: "secret",
    });

    expect(input).toEqual({
      connection_name: "문서함",
      connection_type: "ftp",
      host: "files.local",
      port: 21,
      username: "docbot",
      password: "secret",
      default_path: "",
      config: { passive: true },
    });
  });

  it("invalidates a pending request when a newer form session starts", () => {
    const guard = createRequestGuard();
    const pending = guard.begin();

    guard.invalidate();

    expect(guard.isCurrent(pending)).toBe(false);
    expect(guard.isCurrent(guard.begin())).toBe(true);
  });
});
