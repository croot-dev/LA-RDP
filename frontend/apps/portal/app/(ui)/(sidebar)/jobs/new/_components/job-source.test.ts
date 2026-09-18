import { describe, expect, it } from "vitest";

import type { ConnectionRow } from "@/lib/api/connections";
import type { Scan } from "@/lib/api/scans";

import {
  canProceed,
  isDuplicateSource,
  isScanning,
  sourceState,
  sourceSummary,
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
  // 수집 범위는 Connection 이 보유하므로 같은 것을 두 번 넣을 이유가 없다.
  it("rejects the same connection twice", () => {
    expect(isDuplicateSource([source()], "1")).toBe(true);
  });

  it("allows another connection", () => {
    expect(isDuplicateSource([source()], "2")).toBe(false);
  });

  it("allows anything when nothing was added", () => {
    expect(isDuplicateSource([], "1")).toBe(false);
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
