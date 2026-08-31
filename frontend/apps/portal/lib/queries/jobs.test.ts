import { describe, expect, it } from "vitest";

import type { JobPage } from "@/lib/api/job-list";

import { jobDetailsQueryOptions, jobRefreshInterval, jobsQueryOptions } from "./jobs";

const filter = { q: "invoice", state: "running", page: 2, size: 25 };

function pageWithStates(...states: JobPage["items"][number]["state"][]): JobPage {
  return {
    items: states.map((state, index) => ({
      job_id: `job-${index}`,
      title: `Job ${index}`,
      state,
      created_at: "2026-08-28T00:00:00.000Z",
      progress: null,
      current_stage: null,
      stages: [],
      issues: { error: null, failed_files: 0, governance_reviews: 0 },
      scan: null,
    })),
    total: states.length,
    counts: { total: states.length, scanning: 0, running: 0, failed: 0, inactive: 0 },
  };
}

describe("jobRefreshInterval", () => {
  it("refreshes a page that still has work in flight", () => {
    expect(jobRefreshInterval(pageWithStates("running"))).toBe(10_000);
    expect(jobRefreshInterval(pageWithStates("scanning"))).toBe(10_000);
  });

  it("stops refreshing once every job has settled", () => {
    expect(jobRefreshInterval(pageWithStates("failed", "done", "inactive"))).toBe(false);
  });

  it("does not refresh when page data is missing", () => {
    expect(jobRefreshInterval(undefined)).toBe(false);
  });
});

describe("jobDetailsQueryOptions", () => {
  it("keys details per job under the shared root", () => {
    const list = jobsQueryOptions(filter);
    const details = jobDetailsQueryOptions("job-1", { enabled: true, live: false });

    expect(details.queryKey[0]).toBe(list.queryKey[0]);
    expect(details.queryKey).toEqual([list.queryKey[0], "details", "job-1"]);
  });

  it("does not fetch a collapsed row", () => {
    expect(jobDetailsQueryOptions("job-1", { enabled: false, live: true }).enabled).toBe(false);
  });

  it("polls only while the job is still running", () => {
    expect(jobDetailsQueryOptions("job-1", { enabled: true, live: true }).refetchInterval).toBe(
      10_000,
    );
    expect(jobDetailsQueryOptions("job-1", { enabled: true, live: false }).refetchInterval).toBe(
      false,
    );
  });
});
