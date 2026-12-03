import { queryOptions } from "@tanstack/react-query";

import {
  getDocumentPoints,
  getDocumentTimeline,
  getJobTimeline,
  getStageComparison,
  listTimingDocuments,
  listTimingJobs,
} from "@/lib/api/performance";

const PERFORMANCE = "performance";

/** 성능 분석은 조회 시점의 기록을 유지. 무거운 기록의 자동 재조회는 하지 않음. */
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
 * 작업들의 단계 처리시간(실행 기록 없이).
 *
 * @param jobIds - 정렬된 작업 번호. 선택한 작업이 없으면 조회 보류
 */
export const stageComparisonQueryOptions = (jobIds: number[]) =>
  queryOptions({
    ...snapshotOptions,
    queryKey: [PERFORMANCE, "stage-comparison", jobIds],
    queryFn: ({ signal }) => getStageComparison(jobIds, signal),
    enabled: jobIds.length >= 1,
  });

export const timingDocumentsQueryOptions = (dateFrom: string, dateTo: string) =>
  queryOptions({
    ...snapshotOptions,
    queryKey: [PERFORMANCE, "documents", dateFrom, dateTo],
    queryFn: ({ signal }) => listTimingDocuments(dateFrom, dateTo, signal),
  });

export const jobTimelineQueryOptions = (jobId: number) =>
  queryOptions({
    ...snapshotOptions,
    queryKey: [PERFORMANCE, "job", jobId],
    queryFn: ({ signal }) => getJobTimeline(jobId, signal),
    enabled: jobId > 0,
  });

/** @param docId - 문서(수집 run). `null` 이면 조회 보류 */
export const documentTimelineQueryOptions = (jobId: number, docId: string | null) =>
  queryOptions({
    ...snapshotOptions,
    queryKey: [PERFORMANCE, "job", jobId, "document", docId],
    queryFn: ({ signal }) => getDocumentTimeline(jobId, docId!, signal),
    enabled: jobId > 0 && docId !== null,
  });

/** @param docId - 문서(수집 run). `null` 이면 조회 보류 */
export const documentPointsQueryOptions = (jobId: number, docId: string | null) =>
  queryOptions({
    ...snapshotOptions,
    queryKey: [PERFORMANCE, "job", jobId, "document", docId, "points"],
    queryFn: ({ signal }) => getDocumentPoints(jobId, docId!, signal),
    enabled: jobId > 0 && docId !== null,
  });
