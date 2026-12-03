import type { paths } from "@ardp/api-client";
import dayjs from "dayjs";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * 처리 시간 분석 화면이 쓰는 Data Handler 조회. 게이트웨이가 `/api/v1/jobs/definitions/*` 로 중계.
 *
 * @packageDocumentation
 */

type Ok<Path extends keyof paths> = paths[Path] extends {
  get: { responses: { 200: { content: { "application/json": infer Body } } } };
}
  ? Body
  : never;

export type TimingJobs = Ok<"/api/v1/jobs/definitions/kpis/step-timings/jobs">;
export type TimingJob = TimingJobs["jobs"][number];

export type TimingDocuments = Ok<"/api/v1/jobs/definitions/kpis/step-timings/documents">;
export type TimingDocument = TimingDocuments["documents"][number];

export type JobTimeline = Ok<"/api/v1/jobs/definitions/kpis/jobs/{job_id}/timeline">;
export type TimelineDocument = JobTimeline["documents"][number];
export type TimelineRun = TimelineDocument["runs"][number];
export type TimelineAttempt = TimelineRun["attempts"][number];

export type DocumentTimeline =
  Ok<"/api/v1/jobs/definitions/kpis/jobs/{job_id}/documents/{doc_id}/timeline">;
export type TimelineStep = DocumentTimeline["steps"][number];
export type TimelineContention = DocumentTimeline["contention"][number];

type JobTimings = Ok<"/api/v1/jobs/definitions/kpis/step-timings">;
export type TimingPoint = JobTimings["points"][number];

/** Compare stage summaries without downloading individual execution records. */
export async function getStageComparison(
  jobIds: number[],
  signal?: AbortSignal,
): Promise<JobTimings> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/kpis/step-timings", {
    params: { query: { job_ids: jobIds, include_points: false } },
    signal,
  });
  if (error || !data) throw new Error(`단계 비교 조회 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 기간 안에 단계 시도가 끝난 작업 목록.
 *
 * @param dateFrom - 시작일(포함, 한국 시간). `YYYY-MM-DD`
 * @param dateTo - 종료일(포함, 한국 시간). `YYYY-MM-DD`
 */
export async function listTimingJobs(
  dateFrom: string,
  dateTo: string,
  signal?: AbortSignal,
): Promise<TimingJobs> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/kpis/step-timings/jobs", {
    params: {
      query: { date_from: dateFrom, date_to: dayjs(dateTo).add(1, "day").format("YYYY-MM-DD") },
    },
    signal,
  });
  if (error || !data) throw new Error(`작업 목록 조회 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 기간 안 작업들이 처리한 문서. 같은 문서를 여러 작업에서 골라 비교하는 목록.
 *
 * @param dateFrom - 시작일(포함, 한국 시간). `YYYY-MM-DD`
 * @param dateTo - 종료일(포함, 한국 시간). `YYYY-MM-DD`
 */
export async function listTimingDocuments(
  dateFrom: string,
  dateTo: string,
  signal?: AbortSignal,
): Promise<TimingDocuments> {
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/kpis/step-timings/documents",
    {
      params: {
        query: { date_from: dateFrom, date_to: dayjs(dateTo).add(1, "day").format("YYYY-MM-DD") },
      },
      signal,
    },
  );
  if (error || !data) throw new Error(`문서 목록 조회 실패: ${detailOf(error)}`);
  return data;
}

/** 작업의 문서별 대기 · 처리 구간과 작업 단위 run. */
export async function getJobTimeline(jobId: number, signal?: AbortSignal): Promise<JobTimeline> {
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/kpis/jobs/{job_id}/timeline",
    { params: { path: { job_id: jobId } }, signal },
  );
  if (error || !data) throw new Error(`작업 타임라인 조회 실패: ${detailOf(error)}`);
  return data;
}

/** 문서 하나의 시도별 구간 · step 요약 · 같은 컴포넌트를 함께 쓴 다른 시도. */
export async function getDocumentTimeline(
  jobId: number,
  docId: string,
  signal?: AbortSignal,
): Promise<DocumentTimeline> {
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/kpis/jobs/{job_id}/documents/{doc_id}/timeline",
    { params: { path: { job_id: jobId, doc_id: docId } }, signal },
  );
  if (error || !data) throw new Error(`문서 타임라인 조회 실패: ${detailOf(error)}`);
  return data;
}

/** 문서 하나의 step 실행 기록(Chunk × step). 섹션 타임라인의 재료. */
export async function getDocumentPoints(
  jobId: number,
  docId: string,
  signal?: AbortSignal,
): Promise<TimingPoint[]> {
  const points: TimingPoint[] = [];
  let offset = 0;
  do {
    const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/kpis/step-timings", {
      params: { query: { job_ids: [jobId], doc_id: docId, offset, limit: 10000 } },
      signal,
    });
    if (error || !data) throw new Error(`실행 기록 조회 실패: ${detailOf(error)}`);
    points.push(...data.points);
    if (data.next_offset == null) break;
    offset = data.next_offset;
  } while (!signal?.aborted);
  signal?.throwIfAborted();
  return points;
}
