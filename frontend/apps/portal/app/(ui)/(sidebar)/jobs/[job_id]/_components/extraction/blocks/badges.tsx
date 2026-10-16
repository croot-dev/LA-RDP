import { Sparkles, TriangleAlert } from "lucide-react";

import { StatusBadge } from "@/components/ardp/status-badge";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { REASON_LABEL, type AutoJudgement, type ReasonKind } from "../model";

/** 표시용 confidence. 정확도가 아니라 추출기가 낸 점수라 단위 없이 표기. */
export function formatConfidence(value: number | null): string {
  return value === null ? "-" : value.toFixed(2);
}

/** 판정별 표시값. */
function judgementView(status: NonNullable<AutoJudgement["status"]>) {
  const index = status === "green" ? 0 : status === "yellow" ? 1 : 2;
  return {
    label: ["자동 검수 통과", "자동 검수 대상", "자동 검수 필요"][index],
    tone: (["success", "review", "error"] as const)[index],
  };
}
/** 산출물의 자동 판정 배지. */
export function AutoStatusBadge({ auto }: { auto: AutoJudgement }) {
  if (auto.status === null) return <StatusBadge tone="waiting">판정 정보 없음</StatusBadge>;
  const view = judgementView(auto.status);
  return (
    <Tooltip>
      <TooltipTrigger>
        <StatusBadge tone={view.tone}>{view.label}</StatusBadge>
      </TooltipTrigger>
    </Tooltip>
  );
}

/** 검토 사유 분류 배지. 색과 함께 글자로 구분. */
export function ReasonBadge({ kind, short = false }: { kind: ReasonKind; short?: boolean }) {
  const Icon = kind === "ai" ? Sparkles : TriangleAlert;
  return (
    <StatusBadge tone={kind === "ai" ? "running" : "review"} dot={false}>
      <Icon aria-hidden="true" className="size-3" />
      {short ? REASON_LABEL[kind].replace(" 확인 필요", "") : REASON_LABEL[kind]}
    </StatusBadge>
  );
}
