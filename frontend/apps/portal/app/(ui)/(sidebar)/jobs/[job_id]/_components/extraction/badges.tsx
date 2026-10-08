import { Sparkles, TriangleAlert } from "lucide-react";

import { StatusBadge } from "@/components/ardp/status-badge";
import type { BlockReview } from "@/lib/api/extractions";

import { REASON_LABEL, type AutoJudgement, type ReasonKind } from "./model";

/** 표시용 confidence. 정확도가 아니라 추출기가 낸 점수라 단위 없이 표기. */
export function formatConfidence(value: number | null): string {
  return value === null ? "confidence 없음" : value.toFixed(2);
}

/** 자동 판정 배지. 파생 판정이면 그 사실을 함께 표기. */
export function AutoStatusBadge({ auto }: { auto: AutoJudgement }) {
  if (auto.status === null) return <StatusBadge tone="waiting">판정 정보 없음</StatusBadge>;
  const label =
    auto.basis === "confidence"
      ? auto.status === "green"
        ? "신뢰도 높음"
        : auto.status === "yellow"
          ? "신뢰도 주의"
          : "신뢰도 낮음"
      : auto.status === "green"
        ? "자동 검사 통과"
        : auto.status === "yellow"
          ? "자동 검토 대상"
          : "자동 검토 필요";
  const tone = auto.status === "green" ? "success" : auto.status === "yellow" ? "review" : "error";
  return (
    <StatusBadge
      tone={tone}
      title={
        auto.basis === "confidence"
          ? "사용자가 설정한 화면 임계값 기준"
          : "blocks.jsonl에 기록된 원본 판정"
      }
    >
      {label}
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

const USER_LABEL = { confirmed: "확인", edited: "수정", held: "보류" } as const;

/** 사용자 검토 상태 배지. 기록이 없으면 미검토. */
export function UserReviewBadge({ review }: { review: BlockReview | undefined }) {
  if (!review) return <StatusBadge tone="waiting">미검토</StatusBadge>;
  const tone =
    review.status === "confirmed" ? "success" : review.status === "edited" ? "running" : "review";
  return <StatusBadge tone={tone}>{USER_LABEL[review.status]}</StatusBadge>;
}
