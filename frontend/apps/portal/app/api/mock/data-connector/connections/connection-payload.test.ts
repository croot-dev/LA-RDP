import { describe, expect, it } from "vitest";

import { parseConnectionPayload } from "./connection-payload";

const valid = {
  connection_name: "영업 DW",
  connection_type: "postgresql",
  host: "dw.local",
  port: 5432,
  username: "reader",
  password: "secret",
  default_path: "sales",
  config: { sslmode: "require" },
};

describe("connection payload", () => {
  it("accepts a complete PostgreSQL registration payload", () => {
    expect(parseConnectionPayload(valid, { passwordRequired: true }).success).toBe(true);
  });

  it("rejects a port outside the TCP range", () => {
    const result = parseConnectionPayload({ ...valid, port: 65536 }, { passwordRequired: true });

    expect(result.success).toBe(false);
  });

  it("rejects malformed JSON values without throwing", () => {
    expect(parseConnectionPayload(null, { passwordRequired: true }).success).toBe(false);
    expect(parseConnectionPayload([], { passwordRequired: true }).success).toBe(false);
  });

  it("accepts an FTP payload that carries no start path", () => {
    const ftp = {
      connection_name: "문서함",
      connection_type: "ftp",
      host: "files.local",
      port: 21,
      username: "docbot",
      password: "secret",
      default_path: "",
      config: { passive: true },
    };

    expect(parseConnectionPayload(ftp, { passwordRequired: true }).success).toBe(true);
  });

  it("still requires a database name for PostgreSQL", () => {
    const result = parseConnectionPayload(
      { ...valid, default_path: "" },
      { passwordRequired: true },
    );

    expect(result.success).toBe(false);
  });

  it("allows an omitted password when updating an existing connection", () => {
    const { password: _password, ...withoutPassword } = valid;

    expect(parseConnectionPayload(withoutPassword, { passwordRequired: false }).success).toBe(true);
  });
});
