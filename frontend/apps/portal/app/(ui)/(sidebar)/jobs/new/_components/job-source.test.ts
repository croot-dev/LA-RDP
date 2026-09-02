import { describe, expect, it } from "vitest";

import type { ConnectionRow } from "@/lib/api/connections";
import type { Scan } from "@/lib/api/scans";

import {
  canProceed,
  defaultPathFor,
  displayPathOf,
  isDuplicateSource,
  isScanning,
  normalizePath,
  pathPrefixOf,
  sourceState,
  sourceSummary,
  usesSchemaPath,
  type JobSource,
} from "./job-source";

const connection = { connection_id: 1, name: "고객상담 NAS" } as ConnectionRow;

function scan(overrides: Partial<Scan> = {}): Scan {
  return {
    scan_id: 1,
    connection_id: 1,
    source_path: "/data/consulting",
    status: "done",
    item_count: 237,
    total_bytes: 1_288_490_188,
    unknown_size_count: 0,
    error: null,
    created_at: "2026-07-20T10:15:00Z",
    started_at: "2026-07-20T10:15:01Z",
    finished_at: "2026-07-20T10:16:00Z",
    ...overrides,
  };
}

function source(overrides: Partial<JobSource> = {}): JobSource {
  return {
    key: "k1",
    connection,
    path: "/data/consulting",
    scanId: 1,
    ...overrides,
  };
}

const size = (bytes: number) => `${bytes} B`;

describe("source state", () => {
  it("is pending before a scan starts", () => {
    expect(sourceState(undefined)).toBe("pending");
  });

  it("maps the scan state onto the row", () => {
    expect(sourceState(scan({ status: "running" }))).toBe("scanning");
    expect(sourceState(scan({ status: "failed" }))).toBe("failed");
    expect(sourceState(scan({ status: "cancelled" }))).toBe("cancelled");
    expect(sourceState(scan())).toBe("done");
  });

  // 서버는 `done` 을 준다.
  it("reads every spelling of a finished scan", () => {
    for (const status of ["done", "succeeded", "success", "completed", "DONE"]) {
      expect(sourceState(scan({ status }))).toBe("done");
    }
  });

  it("keeps waiting on a status it does not know", () => {
    expect(sourceState(scan({ status: "whatever" }))).toBe("scanning");
  });
});

describe("source summary", () => {
  it("counts files once the scan is done", () => {
    expect(sourceSummary(scan(), size)).toBe("237개 항목 (1288490188 B)");
  });

  // 시안의 실패 행은 요약이 `-` 지만 실패 이유를 표시한다.
  it("shows why a scan failed", () => {
    const failed = scan({ status: "failed", error: "경로를 읽지 못했습니다" });

    expect(sourceSummary(failed, size)).toBe("경로를 읽지 못했습니다");
  });

  it("falls back when the failure has no reason", () => {
    expect(sourceSummary(scan({ status: "failed" }), size)).toBe("스캔 실패");
  });

  it("has nothing to summarise before a scan", () => {
    expect(sourceSummary(undefined, size)).toBe("-");
  });
});

describe("duplicate sources", () => {
  it("rejects the same connection and path twice", () => {
    expect(isDuplicateSource([source()], "1", "/data/consulting")).toBe(true);
  });

  it("treats a trailing slash as the same path", () => {
    expect(isDuplicateSource([source()], "1", "/data/consulting/")).toBe(true);
  });

  it("allows another path on the same connection", () => {
    expect(isDuplicateSource([source()], "1", "/data/share")).toBe(false);
  });

  it("allows the same path on another connection", () => {
    expect(isDuplicateSource([source()], "2", "/data/consulting")).toBe(false);
  });
});

describe("default path", () => {
  it("starts FTP at the root", () => {
    expect(defaultPathFor("ftp")).toBe("/");
    expect(defaultPathFor("sftp")).toBe("/");
  });

  it("starts PostgreSQL at the public schema", () => {
    expect(defaultPathFor("postgres")).toBe("public");
    expect(defaultPathFor("postgresql")).toBe("public");
  });

  it("reads the type case-insensitively", () => {
    expect(defaultPathFor("FTP")).toBe("/");
  });

  it("leaves an unknown type empty", () => {
    expect(defaultPathFor("s3")).toBe("");
  });
});

describe("schema-shaped paths", () => {
  it("asks PostgreSQL for a schema, not a directory", () => {
    expect(usesSchemaPath("postgres")).toBe(true);
    expect(usesSchemaPath("postgresql")).toBe(true);
    expect(usesSchemaPath("ftp")).toBe(false);
  });
});

describe("path prefix", () => {
  const withType = (connectionType: string, config: Record<string, unknown>) =>
    ({ connection_id: 1, connection_type: connectionType, config }) as ConnectionRow;
  const ftp = (config: Record<string, unknown>) => withType("ftp", config);

  it("takes the base path the connection was registered with", () => {
    expect(pathPrefixOf(ftp({ base_path: "/policies" }))).toBe("/policies");
  });

  it("drops a trailing slash so joining does not double it", () => {
    expect(pathPrefixOf(ftp({ base_path: "/policies/" }))).toBe("/policies");
  });
  // 붙일 것이 없으면 접두사를 보이지 않는다.
  it("has no prefix at the root or with nothing registered", () => {
    expect(pathPrefixOf(ftp({ base_path: "/" }))).toBe("");
    expect(pathPrefixOf(ftp({}))).toBe("");
  });

  it("never prefixes a schema", () => {
    expect(pathPrefixOf(withType("postgres", { base_path: "/x" }))).toBe("");
  });
});

describe("the path shown in the source list", () => {
  const withType = (connectionType: string, config: Record<string, unknown>) =>
    ({ connection_id: 1, connection_type: connectionType, config }) as ConnectionRow;

  const source = (connection: ConnectionRow, path: string): JobSource => ({
    key: "source-1",
    connection,
    path,
  });

  it("puts the prefix in front of what was typed", () => {
    const ftp = withType("ftp", { base_path: "/policies" });
    expect(displayPathOf(source(ftp, "2026"))).toBe("/policies/2026");
    expect(displayPathOf(source(ftp, "/2026"))).toBe("/policies/2026");
  });

  // 접두사만으로 스캔한다 — 그 아래 전부가 대상이다.
  it("shows the prefix alone when nothing was typed", () => {
    const ftp = withType("ftp", { base_path: "/policies" });
    expect(displayPathOf(source(ftp, ""))).toBe("/policies");
    expect(displayPathOf(source(ftp, "   "))).toBe("/policies");
  });

  it("shows the typed path as it is when there is no prefix", () => {
    expect(displayPathOf(source(withType("ftp", {}), "/data/share"))).toBe("/data/share");
    expect(displayPathOf(source(withType("postgres", { base_path: "/x" }), "public"))).toBe(
      "public",
    );
  });

  it("reads an empty path with no prefix as the root", () => {
    expect(displayPathOf(source(withType("ftp", {}), ""))).toBe("/");
  });
});

describe("normalize path", () => {
  it("reads an empty path as the root", () => {
    expect(normalizePath("")).toBe("/");
    expect(normalizePath("   ")).toBe("/");
  });

  it("keeps the root itself", () => {
    expect(normalizePath("/")).toBe("/");
  });

  it("drops trailing slashes", () => {
    expect(normalizePath("/data/share//")).toBe("/data/share");
  });
});

describe("proceeding to the next step", () => {
  it("needs a job name", () => {
    expect(canProceed(["done"], "  ", 1)).toBe(false);
  });

  it("needs at least one selected file", () => {
    expect(canProceed(["done"], "고객 상담", 0)).toBe(false);
  });

  // 스캔 중에 넘어가면 이후 발견된 파일이 선택에서 빠진다.
  it("waits while any source is still scanning", () => {
    expect(isScanning(["done", "scanning"])).toBe(true);
    expect(canProceed(["done", "scanning"], "고객 상담", 3)).toBe(false);
  });

  it("needs a source that finished scanning", () => {
    expect(canProceed(["failed"], "고객 상담", 3)).toBe(false);
    expect(canProceed(["pending"], "고객 상담", 3)).toBe(false);
  });

  // 실패한 Source 를 지우지 않아도 진행할 수 있다.
  it("proceeds when a good source sits beside a failed one", () => {
    expect(canProceed(["done", "failed"], "고객 상담", 3)).toBe(true);
  });
});
