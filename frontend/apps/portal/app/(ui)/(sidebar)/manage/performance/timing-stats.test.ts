import { describe, expect, it } from "vitest";

import type { TimingPoint } from "@/lib/api/performance";

import {
  executionKey,
  fileTimingPoints,
  runStartsOf,
  standing,
  stepStats,
  summarize,
  unitKey,
} from "./timing-stats";

function point(overrides: Partial<TimingPoint>): TimingPoint {
  return {
    stage: "semantic",
    job_id: 1,
    run_id: "run-a",
    attempt_seq: 1,
    doc_id: "doc-a",
    doc_name: "a.pdf",
    chunk_no: 1,
    section_id: "sec-1",
    section_piece: 1,
    step: "analyze",
    step_seq: 0,
    models: "model-a",
    duration_ms: 1000,
    started_at: null,
    ended_at: null,
    ...overrides,
  };
}

describe("fileTimingPoints", () => {
  it("sums chunks per job, file and step without changing source records", () => {
    const source = [
      point({}),
      point({ chunk_no: 2, duration_ms: 2000 }),
      point({ step: "judge" }),
      point({ doc_id: "doc-b" }),
      point({ job_id: 2 }),
    ];
    const result = fileTimingPoints(source);
    expect(result).toHaveLength(4);
    expect(result[0]).toMatchObject({ duration_ms: 3000, chunk_no: null, started_at: null });
    expect(source[0].duration_ms).toBe(1000);
    expect(fileTimingPoints([])).toEqual([]);
  });
});

describe("unit and execution keys", () => {
  it("treat a retry as the same chunk but a different execution", () => {
    const first = point({ attempt_seq: 1 });
    const retry = point({ attempt_seq: 2 });
    expect(unitKey(first)).toBe(unitKey(retry));
    expect(executionKey(first)).not.toBe(executionKey(retry));
  });

  it("uses the document as the unit for document-level steps", () => {
    expect(unitKey(point({ chunk_no: null, section_id: null, section_piece: null }))).toBe(
      "1:doc-a",
    );
  });

  it("keeps the same chunk of different jobs apart", () => {
    expect(unitKey(point({ job_id: 1 }))).not.toBe(unitKey(point({ job_id: 2 })));
  });
});

describe("summarize", () => {
  it("counts unique chunks separately from executions including retries", () => {
    const stats = summarize([
      point({ duration_ms: 1000 }),
      point({ attempt_seq: 2, duration_ms: 3000 }),
      point({ chunk_no: 2, duration_ms: 2000 }),
    ]);
    expect(stats.units).toBe(2);
    expect(stats.executions).toBe(3);
    expect(stats.median).toBe(2000);
    expect(stats.max).toBe(3000);
  });
});

describe("stepStats", () => {
  it("orders steps by lineage order instead of name", () => {
    const stats = stepStats([
      point({ step: "judge", step_seq: 1 }),
      point({ step: "analyze", step_seq: 0 }),
      point({ step: "zeta", step_seq: 2 }),
    ]);
    expect(stats.map((item) => item.step)).toEqual(["analyze", "judge", "zeta"]);
  });
});

describe("standing", () => {
  it("places an execution against the same step by share of faster runs and median ratio", () => {
    const points = [1000, 2000, 3000, 4000].map((ms, index) =>
      point({ chunk_no: index + 1, duration_ms: ms }),
    );
    const result = standing(points[3], points);
    expect(result.slowerThan).toBe(75);
    expect(result.ratio).toBeCloseTo(4000 / 2500);
  });

  it("has no ratio when the median is zero", () => {
    const zero = point({ duration_ms: 0 });
    expect(standing(zero, [zero]).ratio).toBeNull();
  });
});

describe("runStartsOf", () => {
  it("takes the earliest step start per run attempt and skips missing times", () => {
    const starts = runStartsOf([
      point({ started_at: "2026-11-20T00:00:05Z" }),
      point({ chunk_no: 2, started_at: "2026-11-20T00:00:01Z" }),
      point({ attempt_seq: 2, started_at: "2026-11-20T00:10:00Z" }),
      point({ run_id: "run-b", started_at: null }),
    ]);
    expect(starts.get("run-a:1")).toBe(Date.parse("2026-11-20T00:00:01Z"));
    expect(starts.get("run-a:2")).toBe(Date.parse("2026-11-20T00:10:00Z"));
    expect(starts.has("run-b:1")).toBe(false);
  });
});
