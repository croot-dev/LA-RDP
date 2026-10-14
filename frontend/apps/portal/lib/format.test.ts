import { describe, expect, it } from "vitest";

import type { ConnectionRow } from "@/lib/api/connections";

import { connectionUriOf, formatDuration } from "./format";

describe("formatDuration", () => {
  it("drops zero units", () => {
    expect(formatDuration(3903)).toBe("1시간 5분 3초");
    expect(formatDuration(120)).toBe("2분");
    expect(formatDuration(3600)).toBe("1시간");
  });

  it("keeps hours past a day", () => {
    expect(formatDuration(90_000)).toBe("25시간");
  });

  it("rounds unit conversion residue", () => {
    expect(formatDuration(3599.9999)).toBe("1시간");
  });

  it("handles zero and invalid input", () => {
    expect(formatDuration(0)).toBe("0초");
    expect(formatDuration(-1)).toBe("-");
    expect(formatDuration(Number.NaN)).toBe("-");
  });
});

function row(overrides: Partial<ConnectionRow> = {}): ConnectionRow {
  return {
    connection_id: 1,
    direction_type: "source",
    name: "영업 DW",
    connection_type: "postgres",
    config: { host: "dw.local", port: 5432, username: "reader", database: "sales" },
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

describe("connection uri", () => {
  // 좁은 표 칸에는 스킴을 빼고, 호버 카드처럼 자리가 있는 곳에서만 붙인다.
  it("leaves the scheme out by default", () => {
    expect(connectionUriOf(row())).toBe("reader@dw.local:5432/sales");
  });

  it("prefixes the connection type when asked", () => {
    expect(connectionUriOf(row(), { withScheme: true })).toBe(
      "postgres://reader@dw.local:5432/sales",
    );
  });

  // ftp 는 경로 키가 base_path 다. 앞의 슬래시를 두 번 찍지 않는다.
  it("builds an FTP uri and keeps a single slash", () => {
    const ftp = row({
      connection_type: "ftp",
      config: { host: "files.local", port: 21, username: "docbot", base_path: "/incoming" },
    });

    expect(connectionUriOf(ftp, { withScheme: true })).toBe("ftp://docbot@files.local:21/incoming");
  });

  it("omits the user part when there is no username", () => {
    const anon = row({ config: { host: "dw.local", port: 5432, database: "sales" } });

    expect(connectionUriOf(anon)).toBe("dw.local:5432/sales");
  });

  it("omits the port when the config has none", () => {
    const noPort = row({ config: { host: "dw.local", username: "reader", database: "sales" } });

    expect(connectionUriOf(noPort)).toBe("reader@dw.local/sales");
  });

  it("omits the path when neither database nor base path is set", () => {
    const bare = row({ config: { host: "dw.local", port: 5432, username: "reader" } });

    expect(connectionUriOf(bare)).toBe("reader@dw.local:5432");
  });

  // 모르는 유형이 와도 화면이 깨지지 않아야 한다. 스킴만 그 유형으로 둔다.
  it("still builds something for an unknown type", () => {
    const unknown = row({ connection_type: "s3", config: { host: "s3.local" } });

    expect(connectionUriOf(unknown, { withScheme: true })).toBe("s3://s3.local");
  });

  it("falls back to the server summary when the config is empty", () => {
    const empty = row({ config: {} });

    expect(connectionUriOf(empty)).toBe("dw.local:5432 · sales");
  });

  // Job 의 원천 응답에는 커넥터가 만드는 info_primary 가 없다. config 만으로 조립한다.
  it("builds from config alone when there is no server summary", () => {
    expect(
      connectionUriOf({
        config: { host: "dw.local", port: 5432, username: "reader", database: "sales" },
        connection_type: "postgres",
      }),
    ).toBe("reader@dw.local:5432/sales");
  });

  // 대체할 요약도 없으면 빈 문자열이다. 호출부가 `-` 든 생략이든 정한다.
  it("returns an empty string when nothing can be assembled", () => {
    expect(connectionUriOf({ config: {} })).toBe("");
  });
});
