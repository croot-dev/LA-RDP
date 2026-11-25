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

/** 작업들의 단계 경과 시간과 step 실행 기록. */
export type JobTimings = Ok<"/api/v1/jobs/definitions/kpis/step-timings">;
export type JobStageTimings = JobTimings["jobs"][number];
export type StageTiming = JobStageTimings["stages"][number];
export type TimingPoint = JobTimings["points"][number];

/** `job_ids` 로 한 번에 보낼 수 있는 작업 수. 서버 한도와 같은 값. */
export const MAX_TIMING_JOBS = 100;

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
 * 작업들의 단계별 처리 시간.
 *
 * @param jobIds - 1~{@link MAX_TIMING_JOBS}개
 */
export async function getJobTimings(
  jobIds: number[],
  signal?: AbortSignal,
  includePoints = true,
): Promise<JobTimings> {
  const result: JobTimings = { jobs: [], points: [], truncated: false, next_offset: null };
  for (let start = 0; start < jobIds.length; start += MAX_TIMING_JOBS) {
    const ids = jobIds.slice(start, start + MAX_TIMING_JOBS);
    let offset = 0;
    do {
      const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/kpis/step-timings", {
        params: { query: { job_ids: ids, offset, limit: 10000, include_points: includePoints } },
        signal,
      });
      if (error || !data) throw new Error(`처리 시간 조회 실패: ${detailOf(error)}`);
      if (!offset) result.jobs.push(...data.jobs);
      result.points.push(...data.points);
      if (data.next_offset == null) break;
      if (data.next_offset <= offset)
        throw new Error("처리 시간 조회의 페이지 위치가 올바르지 않습니다.");
      offset = data.next_offset;
    } while (!signal?.aborted);
    signal?.throwIfAborted();
  }
  return result;
}
