import { apiClient } from "@/lib/api/client";

/**
 * Job 의 상태 어휘.
 *
 * @remarks
 * 대문자는 서버 응답값 그대로. 화면에서 소문자로 변환하면 질의 시 재변환이 필요하고,
 * 누락 시 상태 필터가 조용히 전체 조회로 동작.
 *
 * `DRAFT` 는 미실행 Job. 실행을 멈추고 되돌린 Job 도 동일.
 */
export const JOB_STATES = ["DRAFT", "RUNNING", "DONE", "FAILED"] as const;
export type JobState = (typeof JOB_STATES)[number];

export const STAGE_IDS = ["ingest", "extract", "semantic", "relation", "package"] as const;
export type StageId = (typeof STAGE_IDS)[number];

export const STAGE_STATUSES = ["waiting", "running", "completed", "failed"] as const;
export type StageStatus = (typeof STAGE_STATUSES)[number];

export type JobStageSummary = {
  id: StageId;
  status: StageStatus;
  /** 단계 진행률(0–100). 셀 대상이 없어 계산 불가하면 `null` */
  percent: number | null;
};

export type JobPipelineStage = {
  id: StageId;
  done: number | null;
  total: number | null;
  unit: "FILE" | "PAIR" | null;
  in_flight: number;
  failed: number;
};

export type JobPipelineQueue = {
  from: StageId;
  to: StageId;
  count: number | null;
};

export type JobScan = {
  connections: { total: number; done: number; running: number };
  discovered: number;
  file_types: { ext: string; count: number }[];
  more_types: number;
  elapsed_minutes: number;
  healthy: boolean;
};

/**
 * 사용자 조치가 필요한 항목. `details` 요청과 무관하게 목록 응답에 포함.
 *
 * @remarks
 * {@link JobPipelineDetails} 와 분리한 이유는 성격이 상이하기 때문. 파이프라인 수치는
 * 진행 상황 설명, 이쪽은 조치 필요 여부 판단. 상세에 두면 접힌 카드에서 조치 노출 불가.
 */
export type JobIssues = {
  /** Job 을 중단시킨 오류 문구. 없으면 `null` */
  error: string | null;
  failed_files: number;
  governance_reviews: number;
};

/**
 * 스캔 중 Job 의 최소 현황. `details` 요청과 무관하게 목록 응답에 포함.
 *
 * @remarks
 * 스캔 중에는 단계도 진행률도 아직 없어 접힌 카드가 이것 없이는 제목만 남는다.
 * 상세한 발견 내역은 {@link JobScan} 이 담당.
 */
export type JobScanHeadline = {
  /** 지금까지 발견한 파일 수 */
  discovered: number;
  /** 스캔에 참여 중인 Connection 수 */
  connections: number;
  elapsed_minutes: number;
};

/**
 * 파이프라인 수치. 펼친 행이 {@link getJobDetails} 로 따로 받는다.
 *
 * @remarks
 * 목록 응답에 싣지 않는다 — 사람이 펼치는 행은 보통 한둘인데 24건분을 만들게 된다.
 * 조치 근거는 {@link JobIssues} 담당.
 */
export type JobPipelineDetails = {
  stages: JobPipelineStage[];
  queues: JobPipelineQueue[];
  scan: JobScan | null;
};

export type JobRow = {
  job_id: string;
  title: string;
  state: JobState;
  created_at: string;
  progress: { percent: number; at: string } | null;
  current_stage: StageId | null;
  stages: JobStageSummary[];
  issues: JobIssues;
  /** 스캔 중일 때만 채워진다 */
  scan: JobScanHeadline | null;
};

export type JobCounts = {
  total: number;
  draft: number;
  running: number;
  done: number;
  failed: number;
};

const EMPTY_COUNTS: JobCounts = { total: 0, draft: 0, running: 0, done: 0, failed: 0 };

export type JobPage = {
  items: JobRow[];
  total: number;
  counts: JobCounts;
};

export type JobFilter = {
  q?: string;
  state?: string;
  page?: number;
  size?: number;
};

export type JobListQuery = {
  q: string;
  state: string;
  page: string;
  size: string;
};

export function toJobListQuery(filter: JobFilter): JobListQuery {
  return {
    q: filter.q ?? "",
    state: filter.state ?? "",
    page: String(filter.page ?? 1),
    size: String(filter.size ?? 0),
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
  const { data, error } = await apiClient.GET("/api/mock/orchestrator/jobs", {
    params: { query: toJobListQuery(filter) },
  });

  if (error) {
    throw new Error(`Failed to load jobs: ${formatApiError(error)}`);
  }

  if (!data) {
    throw new Error("Failed to load jobs: response contained no data");
  }

  const payload = data as Partial<JobPage>;
  return {
    items: payload.items ?? [],
    total: payload.total ?? 0,
    counts: payload.counts ?? EMPTY_COUNTS,
  };
}

/** Job 등록. 게이트웨이가 `/api/v1/jobs/definitions/*` 를 오케스트레이터로 중계. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function createJob(input: any): Promise<any> {
  const { data, error } = await apiClient.POST("/api/v1/jobs/definitions/{rest}", {
    params: { path: { rest: "jobs" } },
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
export async function getJobDetails(id: string): Promise<JobPipelineDetails> {
  const path = `/api/mock/orchestrator/jobs/${id}/details` as const;
  const { data, error } = await apiClient.GET(path);

  if (error) {
    throw new Error(`Job 상세를 불러오지 못했습니다: ${formatApiError(error)}`);
  }

  if (!data) {
    throw new Error("Job 상세를 불러오지 못했습니다: 응답이 비어 있습니다");
  }

  return data as JobPipelineDetails;
}

/** 실행을 멈추고 `DRAFT` 로 되돌린다. */
export async function draftJob(id: string): Promise<void> {
  const path = `/api/mock/orchestrator/jobs/${id}/draft` as const;
  const { error } = await apiClient.POST(path);
  if (error) throw new Error(`Job 을 작성 중으로 되돌리지 못했습니다: ${formatApiError(error)}`);
}
