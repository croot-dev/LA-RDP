import type {
  JobPipelineDetails,
  JobPipelineStage,
  JobStageSummary,
  JobState,
  StageStatus,
} from "@/lib/api/jobs";

/** API 응답과 별도로 전달하는 기존 카드 보조 영역의 표시 데이터. */
export interface JobPresentation {
  currentStage?: string | null;
  issues?: JobIssues | null;
  scan?: JobScanHeadline | null;
  scanDetails?: JobScan;
}

export type JobScan = {
  connections: { total: number; done: number; running: number };
  discovered: number;
  file_types: { ext: string; count: number }[];
  more_types: number;
  elapsed_minutes: number;
  healthy: boolean;
};

export type JobIssues = {
  /** Job 을 중단시킨 오류 문구. 없으면 `null` */
  error: string | null;
  failed_files: number;
  governance_reviews: number;
};

export type JobScanHeadline = {
  /** 지금까지 발견한 파일 수 */
  discovered: number;
  /** 스캔에 참여 중인 Connection 수 */
  connections: number;
  elapsed_minutes: number;
};

export type JobAction = "error-detail" | "stop-scan" | "scan-detail" | "failed-files" | "review";

export function focusLabel(state: JobState): string {
  return state === "FAILED" ? "중단 지점" : "현재 병목";
}

export function focusDetail(
  currentStage: string | null | undefined,
  details?: JobPipelineDetails,
): string | null {
  if (!currentStage || !details) return null;
  const stage = details.stages.find((candidate) => candidate.id === currentStage);
  if (!stage) return null;
  const label = STAGE_LABEL[currentStage] ?? currentStage;
  if (stage.counts.registered > 0) return `${label} · 대기 ${stage.counts.registered}`;
  return stage.counts.failed > 0 ? `${label} · 실패 ${stage.counts.failed}` : null;
}

export type JobTone = "running" | "error" | "success" | "waiting" | "review";

export const STATE_VIEW: Record<JobState, { label: string; tone: JobTone }> = {
  DRAFT: { label: "작성 중", tone: "waiting" },
  RUNNING: { label: "실행 중", tone: "running" },
  DONE: { label: "완료", tone: "success" },
  FAILED: { label: "실패", tone: "error" },
  CANCELED: { label: "취소", tone: "waiting" },
};

export const STAGE_LABEL: Readonly<Record<string, string>> = {
  ingest: "수집",
  extract: "추출",
  semantic: "의미분석",
  relation: "관계분석",
  package: "패키지",
};

export function isIdle(stage: JobStageSummary): boolean {
  return stage.status === "DRAFT";
}

export function idleLabel(stage: JobStageSummary, state: JobState): string | null {
  if (!isIdle(stage)) return null;
  return state === "RUNNING" ? "대기" : "미수행";
}

const STAGE_STATUS_VIEW: Record<StageStatus, StageBadgeView> = {
  DRAFT: { label: "대기", tone: "waiting" },
  RUNNING: { label: "진행 중", tone: "running" },
  DONE: { label: "완료", tone: "success" },
  FAILED: { label: "실패", tone: "error" },
  CANCELED: { label: "취소", tone: "waiting" },
};

export interface StageBadgeView {
  label: string;
  tone: JobTone;
}

export function stageBadge(
  stage: JobStageSummary,
  state: JobState,
  details?: JobPipelineStage,
): StageBadgeView {
  const failed = details?.counts.failed ?? stage.failed;
  if (failed > 0) return { label: `실패 ${failed}`, tone: "error" };
  const inFlight = details ? details.counts.requested + details.counts.running : 0;
  if (inFlight > 0) return { label: `처리 ${inFlight}`, tone: "running" };
  const status = details?.status ?? stage.status;
  const idle = idleLabel({ ...stage, status }, state);
  return idle ? { label: idle, tone: "waiting" } : STAGE_STATUS_VIEW[status];
}

export const PROGRESS_LABEL = "진행률";

export function stageFill(details: JobPipelineStage): number {
  return Math.min(1, Math.max(0, details.percent / 100));
}

export type ConnectorKind = "done" | "queued" | "blocked" | "plain";

export function connectorKind(status: StageStatus, queued: number | null = null): ConnectorKind {
  if (status === "FAILED") return "blocked";
  if (queued !== null && queued > 0) return "queued";
  if (status === "DONE") return "done";
  return "plain";
}

export type JobMenuItem = "rerun" | "duplicate" | "details" | "draft" | "stop-scan";
export function jobMenu(): JobMenuItem[] {
  return ["details"];
}
export const MENU_LABEL: Record<JobMenuItem, string> = {
  rerun: "Re-run",
  duplicate: "Duplicate",
  details: "Show Details",
  draft: "Draft",
  "stop-scan": "Stop Scanning",
};
