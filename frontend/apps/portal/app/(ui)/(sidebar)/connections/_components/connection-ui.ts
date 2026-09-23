import type { ConnectionType } from "@/lib/api/connections";

/**
 * 유형 배지 색.
 *
 * @remarks
 * 유형 목록의 정본은 커넥터의 `/connection-types` 다. 여기 없는 유형이 와도 화면이
 * 깨지지 않도록 기본색으로 떨어뜨린다.
 */
const TYPE_BADGE: Record<string, string> = {
  postgres: "border-status-running-border bg-status-running-subtle text-status-running",
  ftp: "border-status-success-border bg-status-success-subtle text-status-success",
};

const FALLBACK_BADGE = "border-status-waiting-border bg-status-waiting-subtle text-status-waiting";

/** 그 유형의 배지 색. 모르는 유형이면 중립색. */
export function badgeOf(type: ConnectionType): string {
  return TYPE_BADGE[type] ?? FALLBACK_BADGE;
}

/** {@link StatusBadge} 가 받는 톤 중 Connection 이 쓰는 것. */
type StatusTone = "success" | "error" | "review" | "waiting";

export interface StatusView {
  label: string;
  tone: StatusTone;
}

const UNVERIFIED: StatusView = { label: "미확인", tone: "waiting" };

/**
 * 마지막 연결 시험 결과의 문구와 색.
 *
 * @remarks
 * 커넥터의 `ConnectionStatus` 를 그대로 옮긴다. `warning` 은 붙기는 하는데 느린 것이라
 * 오류와 구분한다.
 */
const STATUS_VIEW: Readonly<Record<string, StatusView>> = {
  unverified: UNVERIFIED,
  ok: { label: "정상", tone: "success" },
  warning: { label: "확인 필요", tone: "review" },
  error: { label: "오류", tone: "error" },
};

/** 상태 코드의 표시 문구와 배지 톤. 값이 늘 수 있어 모르는 것은 미확인으로 떨어뜨린다. */
export function statusView(status: string): StatusView {
  return STATUS_VIEW[status] ?? UNVERIFIED;
}
