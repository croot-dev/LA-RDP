import { describe, expect, it } from "vitest";

import type { ConnectionRow } from "@/lib/api/connections";
import type { Scan, Spec } from "@/lib/api/jobs.schema";

import {
  canProceed,
  isDuplicateSource,
  isScanning,
  normalizePath,
  scannedSources,
  sourceState,
  sourceSummary,
  type JobSource,
} from "./job-source";

const connection = { connection_id: 1, name: "고객상담 NAS" } as ConnectionRow;

function scan(overrides: Partial<Scan> = {}): Scan {
  return {
    id: "s1",
    connection_id: "c1",
    spec_id: "spec1",
    state: "done",
    summary: { files: 237, total_bytes: 1_288_490_188, unreadable: [] },
    error: "",
    ...overrides,
  };
}

function source(overrides: Partial<JobSource> = {}): JobSource {
  return {
    key: "k1",
    connection,
    path: "/data/consulting",
    spec: { id: "spec1" } as Spec,
    scan: scan(),
    ...overrides,
  };
}

const size = (bytes: number) => `${bytes} B`;

describe("source state", () => {
  it("is pending before a scan starts", () => {
    expect(sourceState(source({ scan: null, spec: null }))).toBe("pending");
  });

  it("maps the scan state onto the row", () => {
    expect(sourceState(source({ scan: scan({ state: "running" }) }))).toBe("scanning");
    expect(sourceState(source({ scan: scan({ state: "failed" }) }))).toBe("failed");
    expect(sourceState(source())).toBe("done");
  });
});

describe("source summary", () => {
  it("counts files once the scan is done", () => {
    expect(sourceSummary(source(), size)).toBe("237개 파일 (1288490188 B)");
  });

  // 시안의 실패 행은 요약이 «-» 지만 실패 이유를 표시한다.
  it("shows why a scan failed", () => {
    const failed = source({ scan: scan({ state: "failed", error: "경로를 읽지 못했습니다" }) });

    expect(sourceSummary(failed, size)).toBe("경로를 읽지 못했습니다");
  });

  it("falls back when the failure has no reason", () => {
    expect(sourceSummary(source({ scan: scan({ state: "failed" }) }), size)).toBe("스캔 실패");
  });

  it("has nothing to summarise before a scan", () => {
    expect(sourceSummary(source({ scan: null }), size)).toBe("-");
  });
});

describe("scanned sources", () => {
  it("keeps only the ones that can offer files", () => {
    const ready = source({ key: "ready" });
    const running = source({ key: "running", scan: scan({ state: "running" }) });
    const never = source({ key: "never", spec: null, scan: null });

    expect(scannedSources([ready, running, never]).map((found) => found.key)).toEqual(["ready"]);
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
    expect(canProceed([source()], "  ", 1)).toBe(false);
  });

  it("needs at least one selected file", () => {
    expect(canProceed([source()], "고객 상담", 0)).toBe(false);
  });

  // 스캔 중에 넘어가면 이후 발견된 파일이 선택에서 빠진다.
  it("waits while any source is still scanning", () => {
    const sources = [source(), source({ key: "k2", scan: scan({ state: "running" }) })];

    expect(isScanning(sources)).toBe(true);
    expect(canProceed(sources, "고객 상담", 3)).toBe(false);
  });

  it("needs a source that finished scanning", () => {
    const failed = [source({ scan: scan({ state: "failed" }) })];

    expect(canProceed(failed, "고객 상담", 3)).toBe(false);
  });

  // 실패한 Source 를 지우지 않아도 진행할 수 있다.
  it("proceeds when a good source sits beside a failed one", () => {
    const sources = [source(), source({ key: "k2", scan: scan({ state: "failed" }) })];

    expect(canProceed(sources, "고객 상담", 3)).toBe(true);
  });
});
