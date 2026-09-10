import { describe, expect, it } from "vitest";

import {
  JOB_DETAILS_POLL_MS,
  JOBS_POLL_MS,
  jobDetailsQueryOptions,
  jobsQueryOptions,
} from "./jobs";

const filter = { q: "invoice", state: "RUNNING", page: 2, size: 25 };

/** `refetchInterval` 함수에 넘길 최소한의 query 형태. */
function withItems(items: { status: string }[]) {
  return { state: { data: { items } } } as never;
}

describe("jobsQueryOptions", () => {
  const interval = jobsQueryOptions(filter).refetchInterval as (query: never) => number | false;

  it("polls while a job is still running", () => {
    expect(interval(withItems([{ status: "DONE" }, { status: "RUNNING" }]))).toBe(JOBS_POLL_MS);
  });

  it("stops once every job has settled", () => {
    expect(interval(withItems([{ status: "DONE" }, { status: "FAILED" }]))).toBe(false);
    // 첫 응답 전에는 데이터가 없다. 그때 폴링을 걸면 빈 목록을 계속 부른다.
    expect(interval({ state: { data: undefined } } as never)).toBe(false);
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
    expect(jobDetailsQueryOptions(1, { enabled: true, live: true }).refetchInterval).toBe(
      JOB_DETAILS_POLL_MS,
    );
    expect(jobDetailsQueryOptions(1, { enabled: true, live: false }).refetchInterval).toBe(false);
  });
});
