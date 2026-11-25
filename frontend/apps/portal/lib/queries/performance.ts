import { queryOptions } from "@tanstack/react-query";

import { getJobTimings, listTimingJobs } from "@/lib/api/performance";

const PERFORMANCE = "performance";

/** 성능 분석은 조회 시점의 기록을 유지한다. 무거운 전체 기록의 자동 재조회는 하지 않는다. */
const snapshotOptions = {
  staleTime: Infinity,
  refetchInterval: false,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
  refetchOnMount: false,
  retry: false,
  retryOnMount: false,
} as const;

export const timingJobsQueryOptions = (dateFrom: string, dateTo: string) =>
  queryOptions({
    ...snapshotOptions,
    queryKey: [PERFORMANCE, "jobs", dateFrom, dateTo],
    queryFn: ({ signal }) => listTimingJobs(dateFrom, dateTo, signal),
  });

/**
 * 작업들의 단계별 처리 시간.
 *
 * @param jobIds - 정렬된 작업 번호. 비어 있으면 조회 보류
 */
export const jobTimingsQueryOptions = (jobIds: number[], includePoints = true) =>
  queryOptions({
    ...snapshotOptions,
    queryKey: [PERFORMANCE, "timings", jobIds, includePoints],
    queryFn: ({ signal }) => getJobTimings(jobIds, signal, includePoints),
    enabled: jobIds.length > 0,
  });
