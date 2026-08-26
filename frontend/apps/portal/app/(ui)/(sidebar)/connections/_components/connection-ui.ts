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
