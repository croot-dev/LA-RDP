import { describe, expect, it } from "vitest";

import {
  canDeleteJob,
  canHoldJob,
  canReleaseJob,
  canRerunJob,
  canStartJob,
  isJobHeld,
  shouldPollJob,
} from "./job-policy";

describe("Job business conditions", () => {
  it("starts drafts and reruns only finished Jobs", () => {
    expect(canStartJob({ status: "DRAFT" })).toBe(true);
    expect(canRerunJob({ status: "DRAFT" })).toBe(false);
    expect(canRerunJob({ status: "RUNNING" })).toBe(false);
    for (const status of ["DONE", "FAILED", "CANCELED"] as const) {
      expect(canStartJob({ status })).toBe(false);
      expect(canRerunJob({ status })).toBe(true);
    }
  });

  it("holds only active unheld Jobs and releases held Jobs", () => {
    expect(canHoldJob({ status: "RUNNING", held: false })).toBe(true);
    expect(canHoldJob({ status: "RUNNING", held: true })).toBe(false);
    expect(canHoldJob({ status: "DONE", held: false })).toBe(false);
    expect(canReleaseJob({ status: "RUNNING", held: true })).toBe(true);
    expect(canReleaseJob({ status: "RUNNING", held: false })).toBe(false);
  });

  it("uses either list or detail hold data to stop polling", () => {
    expect(isJobHeld({ status: "RUNNING", holds: [{}] })).toBe(true);
    expect(shouldPollJob({ status: "RUNNING", held: false })).toBe(true);
    expect(shouldPollJob({ status: "RUNNING", held: true })).toBe(false);
    expect(shouldPollJob({ status: "RUNNING", holds: [{}] })).toBe(false);
    expect(shouldPollJob({ status: "DONE" })).toBe(false);
  });

  it("does not delete a running Job", () => {
    expect(canDeleteJob({ status: "RUNNING" })).toBe(false);
    expect(canDeleteJob({ status: "FAILED" })).toBe(true);
  });
});
