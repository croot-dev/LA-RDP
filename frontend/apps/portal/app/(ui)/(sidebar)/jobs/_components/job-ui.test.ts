import { describe, expect, it } from "vitest";
import type { JobPipelineStage, JobStageSummary } from "@/lib/api/jobs";
import {
  connectorKind,
  idleLabel,
  jobBadge,
  stageBadge,
  stageFill,
  STATE_VIEW,
  stageFailureSummary,
} from "./job-ui";

const stage: JobStageSummary = { id: "extract", status: "RUNNING", failed: 0 };
const detail: JobPipelineStage = {
  id: "extract",
  status: "RUNNING",
  percent: 16,
  held: false,
  standby: false,
  standby_kind: "pass",
  counts: {
    total: 150,
    registered: 8,
    requested: 2,
    running: 3,
    standby: 0,
    completed: 20,
    failed: 3,
    aborted: 1,
  },
};

describe("Job status badges", () => {
  it("shows a hold only on running Jobs and preserves review status", () => {
    expect(jobBadge({ status: "RUNNING", holds: [{ stage_id: "extract" }] })).toEqual({
      label: "보류",
      tone: "waiting",
    });
    expect(jobBadge({ status: "STANDBY", held: true })).toEqual(STATE_VIEW.STANDBY);
    expect(jobBadge({ status: "RUNNING", held: true, holds: [] })).toEqual(STATE_VIEW.RUNNING);
  });

  it("preserves contextual labels without overriding an active hold", () => {
    expect(jobBadge({ status: "DRAFT" }, "미수행").label).toBe("미수행");
    expect(jobBadge({ status: "RUNNING", held: true }, "진행 중").label).toBe("보류");
  });
});

describe("stage failure guidance", () => {
  it("shows per-stage failure counts from list data even while the stage is running", () => {
    expect(
      stageFailureSummary([
        { ...stage, failed: 3 },
        { id: "semantic", status: "DONE", failed: 2 },
      ]),
    ).toBe("추출 3건 · 의미분석 2건");
  });
  it("uses received detail counts and falls back for missing stages", () => {
    expect(
      stageFailureSummary(
        [
          { ...stage, failed: 9 },
          { id: "future", status: "FAILED", failed: 2 },
        ],
        { job_id: 1, stages: [detail] },
      ),
    ).toBe("추출 3건 · future 2건");
  });
  it("hides guidance when failure counts are zero, including after recovery", () => {
    expect(stageFailureSummary([stage])).toBeNull();
    expect(
      stageFailureSummary([{ ...stage, failed: 3 }], {
        job_id: 1,
        stages: [{ ...detail, counts: { ...detail.counts, failed: 0 } }],
      }),
    ).toBeNull();
  });
});

describe("Job display from API fields", () => {
  it("restores queued connector styling while preserving blocked priority", () => {
    expect(connectorKind("DONE", 37)).toBe("queued");
    expect(connectorKind("DONE", 0)).toBe("done");
    expect(connectorKind("FAILED", 37)).toBe("blocked");
  });
  it("keeps a running stage running even when some files failed", () => {
    // `counts.failed` 가 3 이어도 단계는 아직 돈다. 수치로 상태를 되짚지 않는다.
    expect(stageBadge(stage, "RUNNING", detail)).toEqual({ label: "처리 3", tone: "running" });
  });
  it("falls back to the status label when nothing is running yet", () => {
    // 받아 두기만 하고 아직 안 도는 것은 배지에 세지 않는다. 그 수는 파이프 위에 있다.
    expect(
      stageBadge(stage, "RUNNING", {
        ...detail,
        counts: { ...detail.counts, running: 0, requested: 10 },
      }),
    ).toEqual({ label: "진행 중", tone: "running" });
  });
  it("shows a held running stage as stopped", () => {
    expect(stageBadge(stage, "RUNNING", { ...detail, held: true })).toEqual({
      label: "보류",
      tone: "waiting",
    });
    expect(stageBadge(stage, "RUNNING", detail, true)).toEqual({
      label: "처리 3",
      tone: "running",
    });
  });
  it("counts failures once the stage itself has failed", () => {
    const failed = { ...stage, status: "FAILED" as const, failed: 4 };
    expect(stageBadge(failed, "RUNNING").label).toBe("실패 4");
    // 상세가 오면 그쪽 수를 쓴다.
    expect(stageBadge(failed, "RUNNING", { ...detail, status: "FAILED" }).label).toBe("실패 3");
  });
  it("uses detail status when it is newer than the list", () => {
    expect(
      stageBadge(stage, "RUNNING", {
        ...detail,
        status: "DONE",
        counts: { ...detail.counts, failed: 0, requested: 0, running: 0 },
      }).label,
    ).toBe("완료");
  });
  it("distinguishes waiting from unperformed stages", () => {
    expect(idleLabel({ ...stage, status: "DRAFT" }, "RUNNING")).toBe("대기");
    expect(idleLabel({ ...stage, status: "DRAFT" }, "FAILED")).toBe("미수행");
    expect(idleLabel(stage, "RUNNING")).toBeNull();
  });
  it("uses server percentage rather than deriving it from counts", () => {
    expect(stageFill({ ...detail, percent: 7 })).toBe(0.07);
    expect(stageFill({ ...detail, percent: 110 })).toBe(1);
    expect(stageFill({ ...detail, percent: -10 })).toBe(0);
  });
  it.each([
    ["DONE", "done"],
    ["FAILED", "blocked"],
    ["RUNNING", "plain"],
    ["DRAFT", "plain"],
    ["CANCELED", "plain"],
  ] as const)("styles %s connectors as %s", (status, expected) => {
    expect(connectorKind(status)).toBe(expected);
  });
  it("labels canceled jobs and stages", () => {
    expect(STATE_VIEW.CANCELED.label).toBe("취소");
    expect(stageBadge({ ...stage, status: "CANCELED" }, "CANCELED").label).toBe("취소");
  });
});
