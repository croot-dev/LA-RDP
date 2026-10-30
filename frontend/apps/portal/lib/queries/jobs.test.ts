import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import {
  JOB_DETAILS_POLL_MS,
  JOBS_POLL_MS,
  jobDetailsQueryOptions,
  jobErrorsQueryOptions,
  jobsQueryOptions,
} from "./jobs";

const filter = { q: "invoice", state: "RUNNING", page: 2, size: 25 };

/** `refetchInterval` 함수에 넘길 최소한의 query 형태. */
function withItems(items: { status: string; held?: boolean }[]) {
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

  it("keeps polling held Jobs until in-flight runs settle", () => {
    expect(interval(withItems([{ status: "RUNNING", held: true }]))).toBe(JOBS_POLL_MS);
    expect(
      interval(
        withItems([
          { status: "RUNNING", held: true },
          { status: "RUNNING", held: false },
        ]),
      ),
    ).toBe(JOBS_POLL_MS);
    expect(interval(withItems([{ status: "DONE", held: true }]))).toBe(false);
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

describe("job errors queries", () => {
  it("scopes error caches by Job, normalized filters and server page", () => {
    const options = jobErrorsQueryOptions(7, { stage_id: "ingest,extract", page: 2 });
    expect(options.queryKey).toEqual(
      jobErrorsQueryOptions(7, { stage_id: "extract,ingest", page: 2 }).queryKey,
    );
    expect(options.queryKey).not.toEqual(
      jobErrorsQueryOptions(8, { stage_id: "extract,ingest", page: 2 }).queryKey,
    );
    expect(options.queryKey).not.toEqual(
      jobErrorsQueryOptions(7, { stage_id: "extract,ingest", page: 1 }).queryKey,
    );
  });

  it("keeps placeholder rows only for page changes of the same Job and filters", () => {
    const client = new QueryClient();
    const original = jobErrorsQueryOptions(7, { stage_id: "extract" });
    const data = { items: [], total: 12, page: 1, size: 10, total_pages: 2 };
    client.setQueryData(original.queryKey, data);
    const previousQuery = client.getQueryCache().find({ queryKey: original.queryKey });
    const next = jobErrorsQueryOptions(7, { stage_id: "extract", page: 2 });
    const placeholder = next.placeholderData as (
      previousData: typeof data | undefined,
      query: typeof previousQuery,
    ) => typeof data | undefined;
    expect(placeholder(data, previousQuery)).toBe(data);
    const changedStage = jobErrorsQueryOptions(7, { stage_id: "ingest" });
    expect(
      (changedStage.placeholderData as typeof placeholder)(data, previousQuery),
    ).toBeUndefined();
    const changedJob = jobErrorsQueryOptions(8, { stage_id: "extract" });
    expect((changedJob.placeholderData as typeof placeholder)(data, previousQuery)).toBeUndefined();
    const changedName = jobErrorsQueryOptions(7, { stage_id: "extract", file_name: "other.pdf" });
    expect(
      (changedName.placeholderData as typeof placeholder)(data, previousQuery),
    ).toBeUndefined();
    const changedRun = jobErrorsQueryOptions(7, { stage_id: "extract", run_id: "target" });
    expect((changedRun.placeholderData as typeof placeholder)(data, previousQuery)).toBeUndefined();
    client.clear();
  });

  it("polls visible running Jobs and stops for settled Jobs", () => {
    expect(jobErrorsQueryOptions(7, {}, { live: true }).refetchInterval).toBe(JOB_DETAILS_POLL_MS);
    expect(jobErrorsQueryOptions(7, {}).refetchInterval).toBe(false);
  });
});
