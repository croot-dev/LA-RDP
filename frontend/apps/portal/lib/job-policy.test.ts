import { describe, expect, it } from "vitest";

import {
  canDeleteJob,
  canHoldJob,
  canReleaseJob,
  canRerunJob,
  canStartJob,
  getJobStartAction,
  isJobHeld,
  shouldPollJob,
} from "./job-policy";

describe("Job business conditions", () => {
  it.each([
    ["DRAFT", false, true, false, false, false, true, "start"],
    ["STANDBY", false, true, false, false, true, true, "start"],
    ["RUNNING", false, false, true, false, true, false, null],
    ["RUNNING", true, true, false, true, true, true, "release"],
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

  it.each(["DRAFT", "STANDBY", "DONE", "FAILED", "CANCELED"] as const)(
    "does not resume %s even when hold data is present",
    (status) => {
      const job = { status, held: true };

      expect(canReleaseJob(job)).toBe(false);
      expect(getJobStartAction(job)).toBe(
        status === "DRAFT" || status === "STANDBY" ? "start" : null,
      );
    },
  );

  it("uses either list or detail hold data to stop polling", () => {
    expect(isJobHeld({ status: "RUNNING", holds: [{}] })).toBe(true);
    expect(shouldPollJob({ status: "RUNNING", held: false })).toBe(true);
    expect(shouldPollJob({ status: "RUNNING", held: true })).toBe(false);
    expect(shouldPollJob({ status: "RUNNING", holds: [{}] })).toBe(false);
    expect(shouldPollJob({ status: "DONE" })).toBe(false);
  });

  it("uses detail hold data for resume and delete eligibility", () => {
    const job = { status: "RUNNING", holds: [{}] } as const;

    expect(canStartJob(job)).toBe(true);
    expect(getJobStartAction(job)).toBe("release");
    expect(canHoldJob(job)).toBe(false);
    expect(canDeleteJob(job)).toBe(true);
  });

  it("uses an explicit list hold flag before detail hold data", () => {
    const job = { status: "RUNNING", held: false, holds: [{}] } as const;

    expect(isJobHeld(job)).toBe(false);
    expect(getJobStartAction(job)).toBeNull();
    expect(canHoldJob(job)).toBe(true);
    expect(canDeleteJob(job)).toBe(false);
  });
});
