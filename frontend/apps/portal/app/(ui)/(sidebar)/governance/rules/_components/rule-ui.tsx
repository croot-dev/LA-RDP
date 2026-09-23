import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import type { RuleStatus } from "@/lib/api/rules";

export const statusLabels: Record<RuleStatus, string> = {
  CANDIDATE: "검토 대기",
  ACTIVE: "활성",
  INACTIVE: "비활성",
  REJECTED: "반려",
};
export function RuleBadge({ status }: { status: RuleStatus }) {
  return (
    <StatusBadge
      tone={status === "ACTIVE" ? "success" : status === "REJECTED" ? "error" : "waiting"}
    >
      {statusLabels[status]}
    </StatusBadge>
  );
}
export function Retry({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <div role="alert" className="space-y-2 py-4">
      <p className="text-destructive text-sm">{error.message}</p>
      <Button variant="outline" size="sm" onClick={retry}>
        다시 시도
      </Button>
    </div>
  );
}
