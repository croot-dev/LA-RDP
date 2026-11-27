import type { StatusBadgeProps } from "@/components/ardp/status-badge";
import type { GdGroupStatus } from "@/lib/api/gd-groups";

/** 지식 그룹 상태의 화면 표기. 목록과 상세가 같은 표기를 쓰기 위해 한곳에 둔다. */
export const GD_STATUS: Record<GdGroupStatus, { label: string; tone: StatusBadgeProps["tone"] }> = {
  CREATING: { label: "생성 중", tone: "running" },
  CANCELLING: { label: "취소 중", tone: "review" },
  READY: { label: "사용 가능", tone: "success" },
  FAILED: { label: "실패", tone: "error" },
  DELETING: { label: "삭제 중", tone: "review" },
  DELETED: { label: "삭제됨", tone: "waiting" },
};
