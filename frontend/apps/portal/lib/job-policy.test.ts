import { describe, expect, it } from "vitest";

import {
  canContinueJob,
  canDeleteJob,
  canHoldJob,
  canReleaseJob,
  canRerunJob,
  canStartJob,
  getJobStartAction,
  isJobHeld,
  isWholeJobHeld,
  shouldPollJob,
} from "./job-policy";

describe("Job business conditions", () => {
  it("offers continuation independently from holds only for active waiting work", () => {
    const stages = [{ status: "STANDBY" }] as const;
    expect(canContinueJob({ status: "STANDBY", held: true })).toBe(true);
    expect(canContinueJob({ status: "RUNNING" }, stages)).toBe(true);
    expect(canContinueJob({ status: "RUNNING" })).toBe(false);
    for (const status of ["DRAFT", "DONE", "FAILED", "CANCELED"] as const) {
      expect(canContinueJob({ status }, stages)).toBe(false);
    }
  });
  it.each([
    ["DRAFT", false, true, false, false, false, true, "start"],
    ["STANDBY", false, false, false, false, false, false, null],
    ["RUNNING", false, false, true, false, false, false, null],
    ["RUNNING", true, false, false, true, false, false, "release"],
    ["DONE", false, false, false, false, true, true, null],
    ["FAILED", false, false, false, false, true, true, null],
    ["CANCELED", false, false, false, false, true, true, null],
  ] as const)(
    "matches the action matrix for %s with held=%s",
    (status, held, start, hold, release, rerun, remove, startAction) => {
      const job = { status, held };

      expect(canStartJob(job)).toBe(start);
      expect(canHoldJob(job)).toBe(hold);
      expect(canReleaseJob(job)).toBe(release);
      expect(canRerunJob(job)).toBe(rerun);
      expect(canDeleteJob(job)).toBe(remove);
      expect(getJobStartAction(job)).toBe(startAction);
    },
  );

  it.each(["DRAFT", "DONE", "FAILED", "CANCELED"] as const)(
    "does not resume %s even when hold data is present",
    (status) => {
      const job = { status, held: true };

      expect(canReleaseJob(job)).toBe(false);
      expect(getJobStartAction(job)).toBe(status === "DRAFT" ? "start" : null);
    },
  );

  it("continues polling in-flight runs even while new dispatch is held", () => {
    expect(isJobHeld({ status: "RUNNING", holds: [{ stage_id: null }] })).toBe(true);
    expect(shouldPollJob({ status: "RUNNING", held: false })).toBe(true);
    expect(shouldPollJob({ status: "RUNNING", held: true })).toBe(true);
    expect(shouldPollJob({ status: "RUNNING", holds: [{ stage_id: "extract" }] })).toBe(true);
    expect(shouldPollJob({ status: "DONE" })).toBe(false);
  });

  it("uses detail hold data for resume and delete eligibility", () => {
    const job = { status: "RUNNING", holds: [{ stage_id: null }] } as const;

    expect(canStartJob(job)).toBe(false);
    expect(getJobStartAction(job)).toBe("release");
    expect(canHoldJob(job)).toBe(false);
    expect(canDeleteJob(job)).toBe(true);
  });

  it("distinguishes stage holds from a whole Job hold", () => {
    const job = { status: "RUNNING", held: true, holds: [{ stage_id: "extract" }] } as const;
    expect(isJobHeld(job)).toBe(true);
    expect(isWholeJobHeld(job)).toBe(false);
    expect(getJobStartAction(job)).toBe("release");
    expect(canHoldJob(job)).toBe(true);
    expect(canDeleteJob(job)).toBe(false);
  });

  it("does not infer whole-Job hold from the list flag", () => {
    const job = { status: "RUNNING", held: true } as const;
    expect(isWholeJobHeld(job)).toBe(false);
    expect(canDeleteJob(job)).toBe(false);
    expect(canHoldJob(job)).toBe(false);
  });

  it("uses refreshed hold details before the list flag", () => {
    expect(isJobHeld({ status: "RUNNING", held: true, holds: [] })).toBe(false);
    expect(isJobHeld({ status: "RUNNING", held: false, holds: [{ stage_id: "package" }] })).toBe(
      true,
    );
  });

  it("keeps review and hold release independent when both are present", () => {
    const job = { status: "STANDBY", holds: [{ stage_id: null }] } as const;
    expect(canReleaseJob(job)).toBe(true);
    expect(canStartJob(job)).toBe(false);
    expect(canRerunJob(job)).toBe(false);
    expect(canDeleteJob(job)).toBe(false);
  });
});
