import { describe, expect, it } from "vitest";
import type { JobPipelineStage, JobStageSummary } from "@/lib/api/jobs";
import { connectorKind, idleLabel, jobMenu, stageBadge, stageFill, STATE_VIEW } from "./job-view";

const stage: JobStageSummary = { id: "extract", status: "RUNNING", failed: 0 };
const detail: JobPipelineStage = {
  id: "extract",
  status: "RUNNING",
  percent: 16,
  counts: {
    total: 150,
    registered: 8,
    requested: 2,
    running: 3,
    completed: 20,
    failed: 3,
    aborted: 1,
  },
};

describe("Job display from API fields", () => {
  it("restores queued connector styling while preserving blocked priority", () => {
    expect(connectorKind("DONE", 37)).toBe("queued");
    expect(connectorKind("DONE", 0)).toBe("done");
    expect(connectorKind("FAILED", 37)).toBe("blocked");
  });
  it("prioritizes detail failures over in-flight counts", () => {
    expect(stageBadge(stage, "RUNNING", detail)).toEqual({ label: "실패 3", tone: "error" });
    expect(
      stageBadge(stage, "RUNNING", { ...detail, counts: { ...detail.counts, failed: 0 } }),
    ).toEqual({ label: "처리 5", tone: "running" });
  });
  it("uses list failures before details are available", () => {
    expect(stageBadge({ ...stage, failed: 4 }, "RUNNING").label).toBe("실패 4");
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
  it("offers only the connected detail action", () => expect(jobMenu()).toEqual(["details"]));
});
