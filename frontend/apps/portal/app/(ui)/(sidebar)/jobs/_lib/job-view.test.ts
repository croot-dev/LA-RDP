import { describe, expect, it } from "vitest";

import {
  STAGE_IDS,
  type JobPipelineDetails,
  type JobPipelineStage,
  type JobRow,
  type JobStageSummary,
} from "@/lib/api/jobs";

import {
  connectorKind,
  focusDetail,
  focusLabel,
  idleLabel,
  jobMenu,
  PROGRESS_LABEL,
  stageBadge,
  stageFill,
  STAGE_LABEL,
  STATE_VIEW,
} from "./job-view";

function summaryStage(overrides: Partial<JobStageSummary> = {}): JobStageSummary {
  return {
    id: "ingest",
    status: "running",
    percent: 50,
    ...overrides,
  };
}

function pipelineStage(overrides: Partial<JobPipelineStage> = {}): JobPipelineStage {
  return {
    id: "ingest",
    done: 0,
    total: 100,
    unit: null,
    in_flight: 0,
    failed: 0,
    ...overrides,
  };
}

function details(overrides: Partial<JobPipelineDetails> = {}): JobPipelineDetails {
  return {
    stages: [],
    queues: [],
    scan: null,
    ...overrides,
  };
}

function job(overrides: Partial<JobRow> = {}): JobRow {
  return {
    job_id: "job-1",
    title: "고객 상담 데이터 분석",
    state: "RUNNING",
    created_at: "2026-01-01T18:24:11Z",
    progress: { percent: 58, at: "2026-07-01T03:22:11Z" },
    current_stage: "semantic",
    stages: [],
    issues: { error: null, failed_files: 0, governance_reviews: 0 },
    scan: null,
    ...overrides,
  };
}

const runningDetails = details({
  stages: [
    pipelineStage({ id: "ingest", done: 142, total: 150, failed: 2 }),
    pipelineStage({ id: "extract", done: 118, total: 150, failed: 1 }),
    pipelineStage({ id: "semantic", done: 83, total: 150, in_flight: 5 }),
    pipelineStage({ id: "relation", done: 356, total: null, unit: "PAIR", in_flight: 12 }),
    pipelineStage({ id: "package", done: null, total: null }),
  ],
  queues: [
    // 인접하지 않은 짝. `queuedBetweenStages` 가 이것을 고르면 안 된다
    { from: "ingest", to: "semantic", count: 99 },
    { from: "ingest", to: "extract", count: 24 },
    { from: "extract", to: "semantic", count: 35 },
    { from: "semantic", to: "relation", count: null },
    { from: "relation", to: "package", count: null },
  ],
});

const failedDetails = details({
  stages: [
    pipelineStage({ id: "ingest", done: 80, total: 80 }),
    pipelineStage({ id: "extract", done: 80, total: 80 }),
    pipelineStage({ id: "semantic", done: 80, total: 80 }),
    pipelineStage({ id: "relation", done: 2348, total: null, unit: "PAIR", failed: 12 }),
    pipelineStage({ id: "package", done: null, total: null }),
  ],
  queues: [
    { from: "ingest", to: "extract", count: null },
    { from: "extract", to: "semantic", count: null },
    { from: "semantic", to: "relation", count: null },
    { from: "relation", to: "package", count: null },
  ],
});

describe("job view model", () => {
  it("labels every job state", () => {
    expect(STATE_VIEW.DRAFT.label).toBe("작성 중");
    expect(STATE_VIEW.RUNNING.label).toBe("실행 중");
    expect(STATE_VIEW.DONE.label).toBe("완료");
    expect(STATE_VIEW.FAILED.label).toBe("실패");
  });

  it("names every stage the server can send", () => {
    // 문구 자체는 언제든 바뀐다. 빠진 단계가 있으면 화면에 빈 칸이 생기는 것이 문제다.
    for (const id of STAGE_IDS) {
      expect(STAGE_LABEL[id]).toBeTruthy();
    }
    expect(Object.keys(STAGE_LABEL)).toHaveLength(STAGE_IDS.length);
  });

  it("fills a stage by processed ratio when detailed metrics exist", () => {
    expect(
      stageFill(summaryStage({ status: "running" }), pipelineStage({ done: 142, total: 150 })),
    ).toBeCloseTo(142 / 150);
  });

  it("fills a completed stage fully even without a denominator", () => {
    expect(
      stageFill(summaryStage({ status: "completed" }), pipelineStage({ done: 2348, total: null })),
    ).toBe(1);
  });

  it("leaves a waiting stage empty", () => {
    expect(
      stageFill(summaryStage({ status: "waiting" }), pipelineStage({ done: null, total: null })),
    ).toBe(0);
  });

  it("gives a partial fill to a running stage that has no denominator", () => {
    const fill = stageFill(
      summaryStage({ id: "relation", status: "running" }),
      pipelineStage({ id: "relation", done: 356, total: null, unit: "PAIR" }),
    );

    expect(fill).toBeGreaterThan(0);
    expect(fill).toBeLessThan(1);
  });

  it("tells a waiting stage from one that will never run", () => {
    const unstarted = summaryStage({ id: "package", status: "waiting" });

    expect(idleLabel(unstarted, "RUNNING")).toBe("대기");
    expect(idleLabel(unstarted, "FAILED")).toBe("미수행");
    expect(idleLabel(unstarted, "DRAFT")).toBe("미수행");
  });

  it("gives no idle label to a stage that has started", () => {
    expect(idleLabel(summaryStage({ status: "running" }), "RUNNING")).toBeNull();
    expect(idleLabel(summaryStage({ status: "completed" }), "RUNNING")).toBeNull();
  });

  it("names the stage status when there is no detailed data yet", () => {
    expect(stageBadge(summaryStage({ status: "running" }), "RUNNING")).toEqual({
      label: "진행 중",
      tone: "running",
    });
    expect(stageBadge(summaryStage({ status: "completed" }), "RUNNING").label).toBe("완료");
    expect(stageBadge(summaryStage({ status: "waiting" }), "FAILED").label).toBe("미수행");
  });

  it("counts inside the same badge once detailed data arrives", () => {
    const running = summaryStage({ status: "running" });

    expect(stageBadge(running, "RUNNING", pipelineStage({ in_flight: 5 }))).toEqual({
      label: "처리 5",
      tone: "running",
    });
    expect(stageBadge(running, "RUNNING", pipelineStage({ in_flight: 5, failed: 2 }))).toEqual({
      label: "실패 2",
      tone: "error",
    });
  });

  it("falls back to the stage status when detailed counts are all zero", () => {
    expect(
      stageBadge(summaryStage({ status: "completed" }), "RUNNING", pipelineStage()).label,
    ).toBe("완료");
  });

  it("names the bottleneck differently once a job has stopped", () => {
    expect(PROGRESS_LABEL).toBe("진행률");
    expect(focusLabel("RUNNING")).toBe("현재 병목");
    expect(focusLabel("FAILED")).toBe("중단 지점");
  });

  it("reads a bottleneck from current_stage and detailed queue counts", () => {
    const running = job({
      current_stage: "semantic",
      stages: [
        summaryStage({ id: "ingest", status: "running" }),
        summaryStage({ id: "extract", status: "running" }),
        summaryStage({ id: "semantic", status: "running" }),
        summaryStage({ id: "relation", status: "running" }),
        summaryStage({ id: "package", status: "waiting" }),
      ],
    });

    expect(focusDetail(running, runningDetails)).toBe("의미분석 · 대기 35");
  });

  it("counts pairs as pairs when the current failed stage has pair failures", () => {
    const stopped = job({
      state: "FAILED",
      current_stage: "relation",
      stages: [
        summaryStage({ id: "ingest", status: "completed" }),
        summaryStage({ id: "extract", status: "completed" }),
        summaryStage({ id: "semantic", status: "completed" }),
        summaryStage({ id: "relation", status: "failed" }),
        summaryStage({ id: "package", status: "waiting" }),
      ],
    });

    expect(focusDetail(stopped, failedDetails)).toBe("관계분석 · 실패 Pair 12");
  });

  it("has nothing to say without detailed pipeline data", () => {
    expect(focusDetail(job(), undefined)).toBeNull();
    expect(focusDetail(job({ current_stage: null }), runningDetails)).toBeNull();
  });

  it("marks a connector done when the previous stage finished with nothing queued", () => {
    expect(connectorKind(summaryStage({ status: "completed" }), null)).toBe("done");
  });

  it("shows the queued count when files wait between stages", () => {
    expect(connectorKind(summaryStage({ status: "running" }), 24)).toBe("queued");
  });

  it("shows a blocked connector after a failed stage", () => {
    expect(connectorKind(summaryStage({ status: "failed" }), null)).toBe("blocked");
  });

  // 스캔은 상태가 아니라 Job 이 스캔 정보를 들고 있는가로 가른다.
  it("offers scan controls only while scanning", () => {
    expect(jobMenu("RUNNING", true)).toEqual(["stop-scan", "details"]);
    expect(jobMenu("RUNNING")).toEqual(["rerun", "duplicate", "details", "draft"]);
  });

  it("drops the draft action for a job that is already a draft", () => {
    expect(jobMenu("DRAFT")).not.toContain("draft");
  });
});
