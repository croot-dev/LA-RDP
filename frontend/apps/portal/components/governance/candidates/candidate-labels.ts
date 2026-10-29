import type { StatusBadgeProps } from "@/components/ardp/status-badge";
import type { Candidate } from "@/lib/api/candidates";

export const KIND_LABEL = { TERM: "용어", EXPRESSION: "표현", RULE: "규칙" } as const;
export const STATUS_LABEL = {
  CANDIDATE: "검토필요",
  ACTIVE: "승인",
  REJECTED: "반려",
  INACTIVE: "비활성",
} as const;

const STATUS_TONE: Record<Candidate["status"], NonNullable<StatusBadgeProps["tone"]>> = {
  CANDIDATE: "review",
  ACTIVE: "success",
  REJECTED: "error",
  INACTIVE: "waiting",
};

export function candidateStatusTone(status: Candidate["status"]) {
  return STATUS_TONE[status];
}
