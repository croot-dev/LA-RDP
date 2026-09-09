import type { components, paths } from "@ardp/api-client";

import { apiClient } from "@/lib/api/client";

/**
 * Job 의 상태 어휘.
 *
 * @remarks
 * 대문자는 서버 응답값 그대로. 화면에서 소문자로 변환하면 질의 시 재변환이 필요하고,
 * 누락 시 상태 필터가 조용히 전체 조회로 동작.
 */
export type JobState = components["schemas"]["Orchestrator_JobStatus"];
export const JOB_STATES = [
  "DRAFT",
  "RUNNING",
  "DONE",
  "FAILED",
  "CANCELED",
] as const satisfies readonly JobState[];

/** 등록 본문. Source 선택과 Destination 접속 정보. */
export type JobCreate = components["schemas"]["Orchestrator_JobIn"];

export type JobPage = components["schemas"]["Orchestrator_JobPageOut"];
export type JobRow = JobPage["items"][number];
export type JobCounts = JobPage["counts"];
export type JobStageSummary = JobRow["stages"][number];
export type JobPipelineDetails = components["schemas"]["Orchestrator_JobDetailsOut"];
export type JobPipelineStage = JobPipelineDetails["stages"][number];
export type StageStatus = JobStageSummary["status"];

export type JobFilter = NonNullable<
  paths["/api/v1/jobs/definitions/jobs"]["get"]["parameters"]["query"]
>;

export type JobListQuery = Required<JobFilter>;

export function toJobListQuery(filter: JobFilter): JobListQuery {
  return {
    q: filter.q ?? "",
    state: filter.state ?? "",
    page: Math.max(1, filter.page ?? 1),
    size: Math.max(1, filter.size ?? 10),
  };
}

function formatApiError(error: unknown): string {
  if (error instanceof Error) return error.message;
  if (typeof error === "string") return error;
  if (error && typeof error === "object") {
    if ("detail" in error && typeof error.detail === "string") return error.detail;
    if ("message" in error && typeof error.message === "string") return error.message;
  }

  try {
    return JSON.stringify(error);
  } catch {
    return String(error);
  }
}

export async function listJobs(filter: JobFilter): Promise<JobPage> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs", {
    params: { query: toJobListQuery(filter) },
  });

  if (error) {
    throw new Error(`Failed to load jobs: ${formatApiError(error)}`);
  }

  if (!data) {
    throw new Error("Failed to load jobs: response contained no data");
  }

  return data;
}

/** Job 등록. 게이트웨이가 `/api/v1/jobs/definitions/*` 를 오케스트레이터로 중계. */
export async function createJob(input: JobCreate) {
  const { data, error } = await apiClient.POST("/api/v1/jobs/definitions/jobs", {
    body: input,
  });
  if (error || !data) throw new Error(`Job 생성 실패: ${formatApiError(error)}`);
  return data;
}

/**
 * 펼친 행 하나의 파이프라인 상세.
 *
 * @remarks
 * 목록 전체에 `details=true` 를 붙이는 대신 이 경로를 쓴다. 한 번에 펼치는 행은 보통
 * 한둘이라 나머지 상세는 만들어도 버려진다.
 */
export async function getJobDetails(jobId: JobRow["job_id"]): Promise<JobPipelineDetails> {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs/{job_id}/details", {
    params: { path: { job_id: jobId } },
  });

  if (error) {
    throw new Error(`Job 상세를 불러오지 못했습니다: ${formatApiError(error)}`);
  }

  if (!data) {
    throw new Error("Job 상세를 불러오지 못했습니다: 응답이 비어 있습니다");
  }

  if (data.job_id !== jobId) throw new Error("요청한 Job과 상세 응답이 다릅니다.");
  return data;
}
