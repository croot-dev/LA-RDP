import type { components, paths } from "@ardp/api-client";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * `ardp-app-orchestrator` 의 Job API. 게이트웨이가 `/api/v1/jobs/definitions/*` 로 중계.
 *
 * @packageDocumentation
 */

/** 유효한 Job 번호인지 확인. 아니면 요청 전에 예외. */
function assertJobId(jobId: number) {
  if (!Number.isSafeInteger(jobId) || jobId <= 0) throw new Error("올바르지 않은 Job 번호입니다.");
}

function assertStageId(stageId: string) {
  if (!stageId.trim() || stageId === "all") throw new Error("실행할 단계를 선택해 주세요.");
}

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
export type JobOverview = components["schemas"]["Orchestrator_JobOut"];
export type JobHold = components["schemas"]["Orchestrator_HoldOut"];
export type JobReview = components["schemas"]["Orchestrator_ReviewOut"];
export type JobCounts = JobPage["counts"];
export type JobStageSummary = JobRow["stages"][number];
export type JobPipelineDetails = components["schemas"]["Orchestrator_JobDetailsOut"];
export type JobPipelineStage = JobPipelineDetails["stages"][number];
export type StageStatus = JobStageSummary["status"];

/** Job 이 어느 원천에서 얼마나 가져왔는지. 등록 시 고른 Source 의 정본. */
export type JobConnections = components["schemas"]["Orchestrator_JobConnectionsOut"];
export type JobConnectionRow = JobConnections["items"][number];

/** 단계 하나가 다룬 파일 목록. */
export type StageOutputs = components["schemas"]["Orchestrator_StageOutputsOut"];
export type StageOutputRow = StageOutputs["items"][number];

export type JobOutputs = components["schemas"]["Orchestrator_JobOutputsOut"];
export type JobOutputRow = JobOutputs["items"][number];
export type JobOutputStage = JobOutputRow["stages"][number];
export type JobErrors = components["schemas"]["Orchestrator_JobErrorsOut"];
export type JobErrorRow = JobErrors["items"][number];
export type JobErrorsQuery = NonNullable<
  paths["/api/v1/jobs/definitions/jobs/{job_id}/errors"]["get"]["parameters"]["query"]
>;

/** 동일한 조건은 동일한 캐시 키와 요청을 사용한다. 서버 페이지 크기는 최대 100이다. */
export function toJobErrorsQuery(query: JobErrorsQuery): Required<JobErrorsQuery> {
  return {
    stage_id: [
      ...new Set(
        (query.stage_id ?? "")
          .split(",")
          .map((stage) => stage.trim())
          .filter(Boolean),
      ),
    ]
      .sort()
      .join(","),
    file_name: (query.file_name ?? "").trim(),
    run_id: (query.run_id ?? "").trim(),
    page: Number.isFinite(query.page) ? Math.max(1, Math.trunc(query.page!)) : 1,
    size: Number.isFinite(query.size) ? Math.min(100, Math.max(1, Math.trunc(query.size!))) : 10,
  };
}

/** 최신 시도가 실패한 run 목록. 성공한 재시도와 과거 실패 이력은 포함하지 않는다. */
export async function getJobErrors(
  jobId: number,
  query: JobErrorsQuery,
  signal?: AbortSignal,
): Promise<JobErrors> {
  assertJobId(jobId);
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs/{job_id}/errors", {
    params: { path: { job_id: jobId }, query: toJobErrorsQuery(query) },
    signal,
  });
  if (error || !data) throw new Error(`오류 내역 조회 실패: ${detailOf(error)}`);
  return data;
}
export type JobOutputsQuery = NonNullable<
  paths["/api/v1/jobs/definitions/jobs/{job_id}/outputs"]["get"]["parameters"]["query"]
>;

/** Job 전체의 파일별 단계 진행 목록. */
export async function getJobOutputs(jobId: number, query: JobOutputsQuery): Promise<JobOutputs> {
  assertJobId(jobId);
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs/{job_id}/outputs", {
    params: { path: { job_id: jobId }, query },
  });
  if (error || !data) throw new Error(`산출물 목록 조회 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId) throw new Error("요청한 Job과 산출물 응답이 다릅니다.");
  return data;
}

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

/** Job 목록 한 페이지. */
export async function listJobs(filter: JobFilter): Promise<JobPage> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs", {
    params: { query: toJobListQuery(filter) },
  });

  if (error || !data) throw new Error(`Job 목록 조회 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 작업 개요.
 *
 * @remarks
 * 생성된 JobOut 계약을 사용하며 기존 선택 필드는 호환 타입으로 유지한다.
 */
export async function getJobOverview(jobId: string): Promise<JobOverview> {
  const id = Number(jobId);
  assertJobId(id);
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs/{job_id}", {
    params: { path: { job_id: id } },
  });

  if (error || !data) throw new Error(`작업 개요 조회 실패: ${detailOf(error)}`);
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

/** 생성된 Job 의 실행 시작 요청. */
export async function startJob(jobId: JobRow["job_id"]): Promise<void> {
  assertJobId(jobId);
  const { error, response } = await apiClient.POST("/api/v1/jobs/definitions/jobs/{job_id}/start", {
    params: { path: { job_id: jobId } },
  });
  if (error || !response.ok) throw new Error(`Job 시작 실패: ${detailOf(error)}`);
}

/** 지정한 단계 또는 Job 전체의 새 작업 전송을 중지한다. 실행 중인 run 은 완료될 수 있다. */
export async function holdJob(jobId: number, stageId: string | null = null): Promise<void> {
  assertJobId(jobId);
  if (stageId !== null) assertStageId(stageId);
  const { error, response } = await apiClient.POST("/api/v1/jobs/definitions/jobs/{job_id}/holds", {
    params: { path: { job_id: jobId } },
    body: {
      stage_id: stageId,
    },
  });
  if (error || !response.ok) throw new Error(`작업 보류 실패: ${detailOf(error)}`);
}

/** 지정한 범위만 재개한다. all은 Job 전체 보류이며 단계별 보류는 별도로 남는다. */
export async function releaseJob(jobId: number, stageId: string): Promise<void> {
  assertJobId(jobId);
  if (!stageId.trim()) throw new Error("재개할 보류 범위를 선택해 주세요.");
  const { error, response } = await apiClient.DELETE(
    "/api/v1/jobs/definitions/jobs/{job_id}/holds/{stage_id}",
    { params: { path: { job_id: jobId, stage_id: stageId } } },
  );
  if (error || !response.ok) throw new Error(`작업 재개 실패: ${detailOf(error)}`);
}

/** 기존 approve API로 단계의 STANDBY run을 실행 대기열로 옮긴다. 후보 검토 상태는 변경하지 않는다. */
export async function approveJobStage(jobId: number, stageId: string): Promise<JobReview> {
  assertJobId(jobId);
  assertStageId(stageId);
  const { data, error } = await apiClient.POST(
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/approve",
    { params: { path: { job_id: jobId, stage_id: stageId } } },
  );
  if (error || !data) throw new Error(`단계 계속 진행 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId || data.stage_id !== stageId)
    throw new Error("요청한 작업·단계와 승인 응답이 다릅니다.");
  return data;
}

/** 지정한 단계 또는 현재 대기 항목이 있는 단계만 계속 진행한다. 이후 생기는 대기는 건너뛰지 않는다. */
export async function continueJob(jobId: number, stageId?: string): Promise<number> {
  if (stageId !== undefined) return (await approveJobStage(jobId, stageId)).moved;
  const details = await getJobDetails(jobId);
  const stages = details.stages.filter((stage) => stage.counts.standby > 0);
  if (stages.length === 0) throw new Error("계속 진행할 대기 항목이 없습니다.");
  let moved = 0;
  for (const stage of stages) {
    try {
      moved += (await approveJobStage(jobId, stage.id)).moved;
    } catch (cause) {
      if (moved === 0) throw cause;
      const reason = cause instanceof Error ? cause.message : "요청 실패";
      throw new Error(`${moved}건은 진행되었으나 나머지 요청에 실패했습니다. ${reason}`);
    }
  }
  return moved;
}

export type JobStageRetry =
  paths["/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/retry"]["post"]["responses"][200]["content"]["application/json"];
export type JobStageRerun =
  paths["/api/v1/jobs/definitions/jobs/{job_id}/steps/rerun-range"]["post"]["responses"][202]["content"]["application/json"];

/** 실패한 항목을 재시도하고 선행 결과가 있으나 생성되지 않은 항목을 연다. 성공 결과는 유지한다. */
export async function retryJobStage(jobId: number, stageId: string): Promise<JobStageRetry> {
  assertJobId(jobId);
  assertStageId(stageId);
  const { data, error } = await apiClient.POST(
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/retry",
    {
      params: { path: { job_id: jobId, stage_id: stageId } },
    },
  );
  if (error || !data) throw new Error(`단계 실행 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId || data.stage_id !== stageId)
    throw new Error("요청한 작업·단계와 실행 응답이 다릅니다.");
  return data;
}

/** 완료된 단계 하나만 다시 계산한다. 새 Job을 만들거나 이후 단계까지 범위를 넓히지 않는다. */
export async function rerunJobStage(jobId: number, stageId: string): Promise<JobStageRerun> {
  assertJobId(jobId);
  assertStageId(stageId);
  const { data, error } = await apiClient.POST(
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/rerun-range",
    {
      params: { path: { job_id: jobId } },
      body: { from: stageId, to: stageId },
    },
  );
  if (error || !data) throw new Error(`단계 재시작 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId || data.from !== stageId || data.to !== stageId)
    throw new Error("요청한 작업·범위와 재시작 응답이 다릅니다.");
  return data;
}

/** 완료된 Job을 새 버전으로 만들어 바로 시작한다. */
export async function rerunJob(jobId: number): Promise<number> {
  assertJobId(jobId);
  const { data, error } = await apiClient.POST("/api/v1/jobs/definitions/jobs/{job_id}/rerun", {
    params: { path: { job_id: jobId } },
    body: {},
  });
  if (error || !data) throw new Error(`Job 재시작 실패: ${detailOf(error)}`);
  if (!Number.isSafeInteger(data.job_id) || data.job_id <= 0 || data.supersedes_job_id !== jobId) {
    throw new Error("재시작 응답의 Job 번호가 올바르지 않습니다. 목록에서 결과를 확인해 주세요.");
  }
  return data.job_id;
}

/**
 * Job 한 건 삭제.
 *
 * @remarks
 * 딸린 run 과 실행 계보가 함께 삭제되며 복구 불가. 호출 전 사용자 확인 필요.
 * 실행 중에는 Job 전체가 보류된 경우에만 삭제할 수 있다.
 */
export async function deleteJob(jobId: JobRow["job_id"]): Promise<void> {
  assertJobId(jobId);
  const { error, response } = await apiClient.DELETE("/api/v1/jobs/definitions/jobs/{job_id}", {
    params: { path: { job_id: jobId } },
  });
  if (error || !response.ok) throw new Error(`Job 삭제 실패: ${detailOf(error)}`);
}

/**
 * 펼친 행 하나의 파이프라인 상세.
 *
 * @remarks
 * 목록 전체에 `details=true` 를 붙이는 대신 이 경로를 사용. 한 번에 펼치는 행은 보통
 * 한둘이라 나머지 상세는 생성해도 미사용.
 */
export async function getJobDetails(jobId: JobRow["job_id"]): Promise<JobPipelineDetails> {
  assertJobId(jobId);
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/jobs/{job_id}/details", {
    params: { path: { job_id: jobId } },
  });

  if (error || !data) throw new Error(`Job 상세 조회 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId) throw new Error("요청한 Job과 상세 응답이 다릅니다.");
  return data;
}

/** Job 이 어느 Connection 에서 얼마나 가져왔는지. 수집 단계의 원천별 결과. */
export async function getJobConnections(jobId: JobRow["job_id"]): Promise<JobConnections> {
  assertJobId(jobId);
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/jobs/{job_id}/connections",
    { params: { path: { job_id: jobId } } },
  );

  if (error || !data) throw new Error(`원천 정보 조회 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId) throw new Error("요청한 Job과 원천 응답이 다릅니다.");
  return data;
}

/**
 * 단계 하나가 다룬 파일 목록.
 *
 * @param stageId - 단계 식별자. 수집은 `ingest`
 * @param query - `q` 는 이름 부분일치, `status` 는 `orc_run.status`(빈 값이면 전체),
 * `page` 는 1부터 시작
 */
export async function getStageOutputs(
  jobId: JobRow["job_id"],
  stageId: string,
  query: { q?: string; status?: string; page: number; size: number },
): Promise<StageOutputs> {
  assertJobId(jobId);
  const { data, error } = await apiClient.GET(
    "/api/v1/jobs/definitions/jobs/{job_id}/steps/{stage_id}/outputs",
    { params: { path: { job_id: jobId, stage_id: stageId }, query } },
  );

  if (error || !data) throw new Error(`산출물 목록 조회 실패: ${detailOf(error)}`);
  return data;
}
