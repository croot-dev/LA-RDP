import { queryOptions } from "@tanstack/react-query";

import { getJobTimings, listTimingJobs } from "@/lib/api/performance";

const PERFORMANCE = "performance";

/** 진행 중인 단계가 있을 때의 갱신 주기. 끝난 작업만 있으면 다시 조회하지 않음. */
const RUNNING_POLL_MS = 30_000;

export const timingJobsQueryOptions = (dateFrom: string, dateTo: string) =>
  queryOptions({
    queryKey: [PERFORMANCE, "jobs", dateFrom, dateTo],
    queryFn: ({ signal }) => listTimingJobs(dateFrom, dateTo, signal),
  });

/**
 * 작업들의 단계별 처리 시간.
 *
 * @param jobIds - 정렬된 작업 번호. 비어 있으면 조회 보류
 */
export const jobTimingsQueryOptions = (jobIds: number[]) =>
  queryOptions({
    queryKey: [PERFORMANCE, "timings", jobIds],
    queryFn: ({ signal }) => getJobTimings(jobIds, signal),
    enabled: jobIds.length > 0,
    refetchInterval: (query) =>
      query.state.data?.jobs.some((job) =>
        job.stages.some((stage) => stage.status === "running" || stage.status === "standby"),
      )
        ? RUNNING_POLL_MS
        : false,
  });
