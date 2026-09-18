/* eslint-disable @typescript-eslint/no-explicit-any */

import type { components, paths } from "@ardp/api-client";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * Job 의 상태 어휘.
 *
 * @remarks
 * 대문자는 서버 응답값 그대로. 화면에서 소문자로 변환하면 질의 시 재변환이 필요하고,
 * 누락 시 상태 필터가 조용히 전체 조회로 동작.
 */
export type JobState = components["schemas"]["Orchestrator_JobStatus"];

/** 등록 본문. Source 선택과 Destination 접속 정보. */
export type JobCreate = components["schemas"]["Orchestrator_JobIn"];

export type JobPage = components["schemas"]["Orchestrator_JobPageOut"];
export type JobRow = JobPage["items"][number];
export type JobCounts = JobPage["counts"];
export type JobStageSummary = JobRow["stages"][number];
export type JobPipelineDetails = components["schemas"]["Orchestrator_JobDetailsOut"];
export type JobPipelineStage = JobPipelineDetails["stages"][number];
export type StageStatus = JobStageSummary["status"];

/** Job 이 어느 원천에서 얼마나 가져왔는지. 등록 시 고른 Source 의 정본. */
export type JobConnections = components["schemas"]["Orchestrator_JobConnectionsOut"];
export type JobConnectionRow = JobConnections["items"][number];

/** 단계 하나의 진행. 상태별 처리 건수. */
export type StagePipeline = components["schemas"]["Orchestrator_StagePipelineOut"];
export type StageCounts = StagePipeline["counts"];

/** 단계 하나가 다룬 파일 목록. */
export type StageOutputs = components["schemas"]["Orchestrator_StageOutputsOut"];
export type StageOutputRow = StageOutputs["items"][number];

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

export async function listJobs(filter: JobFilter): Promise<JobPage> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs", {
    params: { query: toJobListQuery(filter) },
  });

  if (error) {
    throw new Error(`Failed to load jobs: ${detailOf(error)}`);
  }

  if (!data) {
    throw new Error("Failed to load jobs: response contained no data");
  }

  return data;
}

/** Job 개요. Destination·시각 확장 필드는 스키마 확정 전까지 any로 받는다. */
export async function getJobOverview(jobId: string): Promise<any> {
  const id = Number(jobId);
  if (!Number.isSafeInteger(id) || id <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs/{job_id}", {
    params: { path: { job_id: id } },
  });

  if (error || !data) throw new Error(`Job 상세 정보를 불러오지 못했습니다: ${detailOf(error)}`);
  if (data.job_id !== id) throw new Error("요청한 Job과 개요 응답이 다릅니다.");
  return data;
}

/**
 * Job 등록. 게이트웨이가 `/api/v1/jobs/definitions/*` 를 오케스트레이터로 중계.
 *
 * @returns 생성된 Job 번호
 * @throws 응답에 쓸 수 있는 `job_id` 가 없을 때. 그 값 없이는 시작도 조회도 불가
 */
export async function createJob(input: JobCreate): Promise<JobRow["job_id"]> {
  const { data, error } = await apiClient.POST("/api/v1/jobs/definitions/jobs", {
    body: input,
  });
  if (error || !data) throw new Error(`Job 생성 실패: ${detailOf(error)}`);

  const jobId = (data as { job_id?: unknown }).job_id;
  if (typeof jobId !== "number" || !Number.isSafeInteger(jobId) || jobId <= 0) {
    throw new Error("생성 응답에 유효한 Job 번호가 없습니다. 목록에서 생성 결과를 확인해 주세요.");
  }
  return jobId;
}

/** 생성된 Job의 실행 시작 요청. */
export async function startJob(jobId: JobRow["job_id"]): Promise<void> {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { error, response } = await apiClient.POST("/api/v1/jobs/definitions/jobs/{job_id}/start", {
    params: { path: { job_id: jobId } },
  });
  if (error || !response.ok) throw new Error(`Job 시작 실패: ${detailOf(error)}`);
}

/**
 * Job 한 건을 지운다.
 *
 * @remarks
 * 딸린 run 과 실행 계보가 함께 사라진다. 되돌릴 수 없으므로 부르기 전에 되묻는다.
 * 돌고 있는 Job 은 서버가 409 로 거절한다.
 */
export async function deleteJob(jobId: JobRow["job_id"]): Promise<void> {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { error, response } = await apiClient.DELETE("/api/v1/jobs/definitions/jobs/{job_id}", {
    params: { path: { job_id: jobId } },
  });
  if (error || !response.ok) throw new Error(`Job 삭제 실패: ${detailOf(error)}`);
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
    throw new Error(`Job 상세를 불러오지 못했습니다: ${detailOf(error)}`);
  }

  if (!data) {
    throw new Error("Job 상세를 불러오지 못했습니다: 응답이 비어 있습니다");
  }

  if (data.job_id !== jobId) throw new Error("요청한 Job과 상세 응답이 다릅니다.");
  return data;
}

/** Job 이 어느 Connection 에서 얼마나 가져왔는지 조회. 수집 단계의 원천별 결과. */
export async function getJobConnections(jobId: JobRow["job_id"]): Promise<JobConnections> {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/jobs/{job_id}/connections",
    { params: { path: { job_id: jobId } } },
  );

  if (error) {
    throw new Error(`원천 정보를 불러오지 못했습니다: ${detailOf(error)}`);
  }

  if (!data) {
    throw new Error("원천 정보를 불러오지 못했습니다: 응답이 비어 있습니다");
  }

  if (data.job_id !== jobId) throw new Error("요청한 Job과 원천 응답이 다릅니다.");
  return data;
}

/**
 * 단계 하나의 진행 조회.
 *
 * @remarks
 * `/details` 가 다섯 단계를 한 번에 주지만 이 경로는 한 칸만 준다. 상세 화면은 고른
 * STEP 하나만 그리므로, 나머지 넷을 받아 버리지 않기 위함.
 *
 * @param stageId - 단계 식별자. 수집은 `ingest`
 */
export async function getStagePipeline(
  jobId: JobRow["job_id"],
  stageId: string,
): Promise<StagePipeline> {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/pipeline",
    { params: { path: { job_id: jobId, stage_id: stageId } } },
  );

  if (error) {
    throw new Error(`단계 진행을 불러오지 못했습니다: ${detailOf(error)}`);
  }

  if (!data) {
    throw new Error("단계 진행을 불러오지 못했습니다: 응답이 비어 있습니다");
  }

  return data;
}

/**
 * 단계 하나가 다룬 파일 목록.
 *
 * @param stageId - 단계 식별자. 수집은 `ingest`
 * @param query - `q` 는 이름 부분일치, `status` 는 `orc_run.status`(빈 값이면 전체),
 * `page` 는 **1부터**
 */
export async function getStageOutputs(
  jobId: JobRow["job_id"],
  stageId: string,
  query: { q?: string; status?: string; page: number; size: number },
): Promise<StageOutputs> {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/outputs",
    { params: { path: { job_id: jobId, stage_id: stageId }, query } },
  );

  if (error) {
    throw new Error(`산출물 목록을 불러오지 못했습니다: ${detailOf(error)}`);
  }

  if (!data) {
    throw new Error("산출물 목록을 불러오지 못했습니다: 응답이 비어 있습니다");
  }

  return data;
}
