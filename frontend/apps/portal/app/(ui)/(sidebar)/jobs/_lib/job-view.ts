import type {
  JobPipelineDetails,
  JobPipelineStage,
  JobRow,
  JobStageSummary,
  JobState,
  StageId,
  StageStatus,
} from "@/lib/api/jobs";

export type JobTone = "running" | "error" | "success" | "waiting" | "review";

export const STATE_VIEW: Record<JobState, { label: string; tone: JobTone }> = {
  DRAFT: { label: "작성 중", tone: "waiting" },
  RUNNING: { label: "실행 중", tone: "running" },
  DONE: { label: "완료", tone: "success" },
  FAILED: { label: "실패", tone: "error" },
};

export const STAGE_LABEL: Record<StageId, string> = {
  ingest: "수집",
  extract: "추출",
  semantic: "의미분석",
  relation: "관계분석",
  package: "패키지",
};

export function isIdle(stage: JobStageSummary): boolean {
  return stage.status === "waiting";
}

export function idleLabel(stage: JobStageSummary, state: JobState): string | null {
  if (!isIdle(stage)) return null;
  // 실행 중 Job 의 미착수는 `대기`, 멈춘 Job 의 미착수는 `미수행`.
  return state === "RUNNING" ? "대기" : "미수행";
}

const STAGE_STATUS_VIEW: Record<StageStatus, StageBadgeView> = {
  waiting: { label: "대기", tone: "waiting" },
  running: { label: "진행 중", tone: "running" },
  completed: { label: "완료", tone: "success" },
  failed: { label: "실패", tone: "error" },
};

/** 단계 칸 머리에 표시할 뱃지. */
export interface StageBadgeView {
  label: string;
  tone: JobTone;
}

/**
 * 단계 뱃지의 문구와 톤.
 *
 * @remarks
 * 접힘·펼침에서 뱃지가 사라지거나 다른 요소로 교체되지 않고 같은 자리에서
 * 문구만 상세해지도록 하기 위한 단일 진입점.
 *
 * @param stage - 목록 summary 의 단계
 * @param state - Job 상태. 미착수 표기를 `대기`/`미수행` 으로 가름
 * @param details - 펼친 카드의 단계 수치. 없으면 상태 이름만
 * @returns 실패 건수 → 처리 건수 → 상태 이름 순으로 우선 적용한 결과
 */
export function stageBadge(
  stage: JobStageSummary,
  state: JobState,
  details?: JobPipelineStage,
): StageBadgeView {
  if (details && details.failed > 0) return { label: `실패 ${details.failed}`, tone: "error" };
  if (details && details.in_flight > 0) {
    return { label: `처리 ${details.in_flight}`, tone: "running" };
  }

  const idle = idleLabel(stage, state);
  return idle ? { label: idle, tone: "waiting" } : STAGE_STATUS_VIEW[stage.status];
}

/** 카드 상단 진행률 줄의 라벨. Job 상태와 무관하게 하나. */
export const PROGRESS_LABEL = "진행률";

export function focusLabel(state: JobState): string {
  return state === "FAILED" ? "중단 지점" : "현재 병목";
}

function findPipelineStage(
  details: JobPipelineDetails | undefined,
  stageId: StageId,
): JobPipelineStage | undefined {
  return details?.stages.find((stage) => stage.id === stageId);
}

function queuedIntoStage(details: JobPipelineDetails | undefined, stageId: StageId): number | null {
  const stageIndex = details?.stages.findIndex((stage) => stage.id === stageId) ?? -1;
  if (!details || stageIndex <= 0) return null;

  const previousStageId = details.stages[stageIndex - 1].id;
  return queuedBetweenStages(details, previousStageId, stageId);
}

export function queuedBetweenStages(
  details: JobPipelineDetails,
  from: StageId,
  to: StageId,
): number | null {
  const queue = details.queues.find((candidate) => candidate.from === from && candidate.to === to);
  return queue?.count ?? null;
}

/**
 * 병목 또는 중단 지점의 한 줄 표기.
 *
 * @param job - 현재 단계를 아는 목록 summary
 * @param details - 펼친 행이 받은 파이프라인 수치. 없으면 판단 근거가 없다
 * @returns `단계 · 대기 n` 또는 `단계 · 실패 n`. 말할 것이 없으면 `null`
 */
export function focusDetail(
  job: Pick<JobRow, "current_stage">,
  details: JobPipelineDetails | undefined,
): string | null {
  const stageId = job.current_stage;
  if (!stageId || !details) return null;

  const queued = queuedIntoStage(details, stageId);
  if (queued !== null && queued > 0) {
    return `${STAGE_LABEL[stageId]} · 대기 ${queued}`;
  }

  const stage = findPipelineStage(details, stageId);
  if (!stage || stage.failed <= 0) return null;

  return `${STAGE_LABEL[stageId]} · 실패${stage.unit === "PAIR" ? " Pair" : ""} ${stage.failed}`;
}

const PARTIAL_FILL = 0.55;

export function stageFill(stage: JobStageSummary, details?: JobPipelineStage): number {
  if (stage.status === "completed") return 1;
  if (stage.status === "waiting") return 0;
  if (!details) return PARTIAL_FILL;
  if (details.done === null) return 0;
  if (details.total === null) return details.done > 0 ? PARTIAL_FILL : 0;
  if (details.total === 0) return 0;
  return Math.min(1, details.done / details.total);
}

export type ConnectorKind = "done" | "queued" | "blocked" | "plain";

export function connectorKind(previous: JobStageSummary, queued: number | null): ConnectorKind {
  if (previous.status === "failed") return "blocked";
  if (queued !== null && queued > 0) return "queued";
  if (previous.status === "completed") return "done";
  return "plain";
}

export type JobMenuItem = "rerun" | "duplicate" | "details" | "draft" | "stop-scan";

/**
 * 카드 메뉴에 넣을 항목.
 *
 * @remarks
 * 스캔 중단은 스캔 정보를 가진 Job 에만 노출. 상태 어휘에 스캔이 없어 판단 근거가
 * `JobRow.scan` 으로 이동.
 *
 * 이미 `DRAFT` 인 Job 은 되돌릴 대상이 없어 해당 항목 제외.
 *
 * @param scanning - 스캔 정보 보유 여부
 */
export function jobMenu(state: JobState, scanning = false): JobMenuItem[] {
  if (scanning) return ["stop-scan", "details"];
  if (state === "DRAFT") return ["rerun", "duplicate", "details"];
  return ["rerun", "duplicate", "details", "draft"];
}

export const MENU_LABEL: Record<JobMenuItem, string> = {
  rerun: "Re-run",
  duplicate: "Duplicate",
  details: "Show Details",
  draft: "Draft",
  "stop-scan": "Stop Scanning",
};

export type JobAction = "error-detail" | "stop-scan" | "scan-detail" | "failed-files" | "review";
