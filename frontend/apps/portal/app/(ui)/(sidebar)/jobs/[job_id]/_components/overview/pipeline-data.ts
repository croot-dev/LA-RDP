import type { JobTone } from "../../../_components/job-ui";

/** `orc_run.status` 의 한글 표기. 상태 목록의 낱말과 같아야 한다. */
const STATUS_LABEL: Record<string, string> = {
  REGISTERED: "등록",
  REQUESTED: "요청",
  RUNNING: "처리 중",
  COMPLETED: "완료",
  FAILED: "실패",
  ABORTED: "중단",
};

/** 그 상태의 표기. 모르는 값은 그대로 보여준다 — 빈 칸보다 낫다. */
export function statusLabel(status: string): string {
  return STATUS_LABEL[status] ?? status;
}

const CLOSED = new Set(["COMPLETED", "FAILED", "ABORTED"]);

/** run 의 종료 여부. 완료 · 실패 · 중단이 종료 상태. */
export function isRunClosed(status: string): boolean {
  return CLOSED.has(status);
}

/** `orc_run.status` 의 배지 톤. `statusColor` 와 달리 {@link StatusBadge} 가 쓴다. */
const STATUS_TONE: Record<string, JobTone> = {
  COMPLETED: "success",
  FAILED: "error",
  RUNNING: "running",
};

/** 그 상태의 배지 톤. 모르는 값은 대기로 본다. */
export function statusTone(status: string): JobTone {
  return STATUS_TONE[status] ?? "waiting";
}


