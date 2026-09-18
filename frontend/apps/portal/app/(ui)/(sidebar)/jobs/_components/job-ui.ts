/**
 * Job 화면의 공용 어휘. 상태·단계 코드를 표시 문구와 색으로 옮기는 표와 함수.
 *
 * @remarks
 * 이 폴더의 모든 컴포넌트가 여기서 문구를 가져온다. 화면마다 따로 적으면 같은 상태가
 * 목록형과 확장형에서 다른 낱말이 된다. 컴포넌트를 import 하지 않으므로 순환 참조 불가.
 */

import type {
  JobPipelineDetails,
  JobPipelineStage,
  JobStageSummary,
  JobState,
  StageStatus,
} from "@/lib/api/jobs";

/**
 * 카드의 보조 영역 표시 데이터.
 *
 * @remarks
 * 서버 응답에 없는 값이라 호출부가 따로 넘긴다. 전부 선택 항목이고, 없으면 해당 영역은
 * 렌더링하지 않는다.
 */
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
  /** `file_types` 에 담지 못하고 남은 확장자 수. `+n` 으로 표시 */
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

/** 이미 받은 단계별 실패 수로 안내한다. 같은 파일이 여러 단계에 걸칠 수 있어 합산하지 않는다. */
export function stageFailureSummary(
  stages: JobStageSummary[],
  details?: JobPipelineDetails,
): string | null {
  const failures = stages.flatMap((stage) => {
    const failed =
      details?.stages.find((item) => item.id === stage.id)?.counts.failed ?? stage.failed;
    return failed > 0 ? [`${STAGE_LABEL[stage.id] ?? stage.id} ${failed.toLocaleString()}건`] : [];
  });
  return failures.length ? failures.join(" · ") : null;
}

export function focusLabel(state: JobState): string {
  return state === "FAILED" ? "중단 지점" : "현재 병목";
}

/**
 * 병목·중단 지점의 보조 문구.
 *
 * @returns `추출 · 대기 37` 형식. 알릴 수치가 없으면 `null`
 */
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
  DRAFT: { label: "대기", tone: "waiting" },
  RUNNING: { label: "실행 중", tone: "running" },
  DONE: { label: "완료", tone: "success" },
  FAILED: { label: "실패", tone: "error" },
  CANCELED: { label: "취소", tone: "waiting" },
};

/**
 * 단계 식별자의 표시 이름.
 *
 * @remarks
 * 키를 `StageId` 로 좁히지 않는다. 서버가 단계를 늘리면 모르는 식별자가 오는데, 그때는
 * 화면이 깨지는 대신 식별자를 그대로 보여준다 — 호출부가 `?? id` 로 받는다.
 */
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

/**
 * 미착수 단계의 표기.
 *
 * @remarks
 * 같은 `DRAFT` 라도 Job 이 도는 중이면 차례를 기다리는 것이고, 멈춰 있으면 영영 돌지
 * 않는다. 둘을 한 문구로 적으면 끝난 Job 의 남은 단계가 기다리는 것처럼 보인다.
 *
 * @returns `대기` 또는 `미수행`. 미착수가 아니면 `null`
 */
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

/**
 * 단계 배지의 문구와 색.
 *
 * @remarks
 * 갈래는 `status` 가 정하고 수치는 그 안에서 문구에만 쓴다. 수치로 갈래를 정하면
 * `RUNNING` 인 단계가 실패 건수 때문에 실패로 표시된다.
 *
 * @param stage - 목록이 준 단계. 상세 도착 전에도 상태 확인 가능
 * @param state - Job 전체 상태. 미착수를 `대기`/`미수행` 으로 구분
 * @param details - 펼친 카드의 상세. 미지정 시 상태만으로 결정
 */
export function stageBadge(
  stage: JobStageSummary,
  state: JobState,
  details?: JobPipelineStage,
): StageBadgeView {
  const status = details?.status ?? stage.status;

  if (status === "RUNNING") {
    const running = details?.counts.running ?? 0;
    return { label: running > 0 ? `처리 ${running}` : "진행 중", tone: "running" };
  }

  if (status === "FAILED") {
    const failed = details?.counts.failed ?? stage.failed;
    return { label: failed > 0 ? `실패 ${failed}` : "실패", tone: "error" };
  }

  const idle = idleLabel({ ...stage, status }, state);
  return idle ? { label: idle, tone: "waiting" } : STAGE_STATUS_VIEW[status];
}

/**
 * 진행 막대의 채움 비율.
 *
 * @returns 0 이상 1 이하. 막대 폭에 그대로 쓰므로 범위 밖 `percent` 는 잘라 낸다
 */
export function stageFill(details: JobPipelineStage): number {
  return Math.min(1, Math.max(0, details.percent / 100));
}

export type ConnectorKind = "done" | "queued" | "blocked" | "plain";

/**
 * 단계 사이 파이프의 종류.
 *
 * @remarks
 * 앞 단계가 실패했으면 뒤에 쌓인 일감이 있어도 `blocked` 다. 흐르지 않는 파이프에
 * 흐름 표시를 하면 막힌 것이 드러나지 않는다.
 *
 * @param status - 앞 단계의 상태
 * @param queued - 뒤 단계가 받아 둔 일감 수
 */
export function connectorKind(status: StageStatus, queued: number | null = null): ConnectorKind {
  if (status === "FAILED") return "blocked";
  if (queued !== null && queued > 0) return "queued";
  if (status === "DONE") return "done";
  return "plain";
}

export type JobMenuItem =
  "start" | "rerun" | "duplicate" | "details" | "draft" | "stop-scan" | "delete";

//: 지울 수 있는 상태. 돌고 있는 Job 은 지우는 «동안»에도 run 이 오가므로 제외한다 —
//: 서버도 `RUNNING` 을 409 로 거절한다.
const DELETABLE: readonly JobState[] = ["DRAFT", "DONE", "FAILED", "CANCELED"];

export function jobMenu(status: JobState): JobMenuItem[] {
  const items: JobMenuItem[] = status === "DRAFT" ? ["start", "details"] : ["details"];
  if (DELETABLE.includes(status)) items.push("delete");
  return items;
}
export const MENU_LABEL: Record<JobMenuItem, string> = {
  start: "Run",
  rerun: "Re-run",
  duplicate: "Duplicate",
  details: "Show Details",
  draft: "Draft",
  "stop-scan": "Stop Scanning",
  delete: "Delete",
};
