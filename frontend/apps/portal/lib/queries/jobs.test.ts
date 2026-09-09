import { describe, expect, it } from "vitest";

import type { JobPage } from "@/lib/api/jobs";

import { jobDetailsQueryOptions, jobRefreshInterval, jobsQueryOptions } from "./jobs";

const filter = { q: "invoice", state: "RUNNING", page: 2, size: 25 };

function pageWithStates(...states: JobPage["items"][number]["status"][]): JobPage {
  return {
    items: states.map((state, index) => ({
      job_id: index + 1,
      title: `Job ${index}`,
      status: state,
      created_at: "2026-08-28T00:00:00.000Z",
      progress: { percent: 0, at: null },
      file_count: 0,
      stages: [],
    })),
    total: states.length,
    counts: { total: states.length, draft: 0, running: 0, done: 0, failed: 0 },
  };
}

describe("jobRefreshInterval", () => {
  it("refreshes a page that still has work in flight", () => {
    expect(jobRefreshInterval(pageWithStates("RUNNING"))).toBe(10_000);
  });

  it("stops refreshing once every job has settled", () => {
    expect(jobRefreshInterval(pageWithStates("DRAFT", "DONE", "FAILED"))).toBe(false);
  });

  it("does not refresh when page data is missing", () => {
    expect(jobRefreshInterval(undefined)).toBe(false);
  });
});

describe("jobDetailsQueryOptions", () => {
  it("keys details per job under the shared root", () => {
    const list = jobsQueryOptions(filter);
    const details = jobDetailsQueryOptions(1, { enabled: true, live: false });

    expect(details.queryKey[0]).toBe(list.queryKey[0]);
    expect(details.queryKey).toEqual([list.queryKey[0], "details", 1]);
  });

  it("does not fetch a collapsed row", () => {
    expect(jobDetailsQueryOptions(1, { enabled: false, live: true }).enabled).toBe(false);
  });

  it("polls only while the job is still running", () => {
    expect(jobDetailsQueryOptions(1, { enabled: true, live: true }).refetchInterval).toBe(10_000);
    expect(jobDetailsQueryOptions(1, { enabled: true, live: false }).refetchInterval).toBe(false);
  });
});
