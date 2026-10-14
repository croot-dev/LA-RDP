import { Sparkles, TriangleAlert } from "lucide-react";

import { StatusBadge } from "@/components/ardp/status-badge";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { REASON_LABEL, type AutoJudgement, type ReasonKind } from "./model";

/** 표시용 confidence. 정확도가 아니라 추출기가 낸 점수라 단위 없이 표기. */
export function formatConfidence(value: number | null): string {
  return value === null ? "-" : value.toFixed(2);
}

/** 판정별 표시값. `short` 는 confidence 없는 목록 행의 문구. */
function judgementView(
  status: NonNullable<AutoJudgement["status"]>,
  basis: AutoJudgement["basis"],
) {
  const index = status === "green" ? 0 : status === "yellow" ? 1 : 2;
  const labels =
    basis === "confidence"
      ? ["신뢰도 높음", "신뢰도 주의", "신뢰도 낮음"]
      : ["자동 검사 통과", "자동 검토 대상", "자동 검토 필요"];
  return {
    label: labels[index],
    short: ["통과", "검토", "필요"][index],
    tone: (["success", "review", "error"] as const)[index],
    basis: basis === "confidence" ? "사용자 설정 임계값 기준" : "추출 결과 판정(blocks.jsonl)",
  };
}

/** 자동 판정 배지. 파생 판정이면 그 사실을 함께 표기. */
export function AutoStatusBadge({ auto }: { auto: AutoJudgement }) {
  if (auto.status === null) return <StatusBadge tone="waiting">판정 정보 없음</StatusBadge>;
  const view = judgementView(auto.status, auto.basis);
  return (
    <Tooltip>
      <TooltipTrigger>
        <StatusBadge tone={view.tone}>{view.label}</StatusBadge>
      </TooltipTrigger>
      <TooltipContent>{view.basis}</TooltipContent>
    </Tooltip>
  );
}

/**
 * 목록용 자동 판정 표시. 판정은 색, 글자는 confidence.
 *
 * @remarks
 * 판정 문구는 `title` 로만 제공. 의미 설명은 상세 영역의 {@link AutoStatusBadge} 담당.
 * confidence 미지정 시 짧은 판정 문구, 판정 없음은 `-`.
 */
export function AutoStatusChip({
  auto,
  confidence,
}: {
  auto: AutoJudgement;
  confidence: number | null;
}) {
  if (auto.status === null) return <span className="text-muted-foreground">-</span>;
  const view = judgementView(auto.status, auto.basis);
  return (
    <StatusBadge tone={view.tone} title={`${view.label} · ${view.basis}`} className="tabular-nums">
      {confidence === null ? view.short : formatConfidence(confidence)}
    </StatusBadge>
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
