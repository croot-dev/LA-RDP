"use client";

import { Check, Loader2, X } from "lucide-react";
import { useId, type Ref } from "react";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { CandidateDetail, ReviewDecision } from "@/lib/api/candidates";
import { formatWhen } from "@/lib/format";
import { cn } from "@/lib/utils";
import { candidateStatusTone, STATUS_LABEL } from "./candidate-labels";

export function CandidateReviewComment({
  value,
  onChange,
  error,
  required = false,
  disabled = false,
  inputRef,
  id,
  className,
}: {
  value: string;
  onChange: (value: string) => void;
  error?: string;
  /** 반려 의견 누락 검증 상태. 승인에는 의견을 필수로 요구하지 않는다. */
  required?: boolean;
  disabled?: boolean;
  inputRef?: Ref<HTMLTextAreaElement>;
  id?: string;
  className?: string;
}) {
  const generatedId = useId();
  const inputId = id ?? generatedId;

  return (
    <section aria-label="검토 의견" className={cn("space-y-3", className)}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <Label htmlFor={inputId}>검토 의견</Label>
        <span className="text-muted-foreground text-xs">반려 시 필수</span>
      </div>
      <Textarea
        ref={inputRef}
        id={inputId}
        value={value}
        disabled={disabled}
        aria-invalid={required}
        aria-describedby={error ? `${inputId}-error` : undefined}
        className="min-h-20 resize-y"
        placeholder="판단 근거 또는 반려 사유를 입력하세요."
        onChange={(event) => onChange(event.target.value)}
      />
      {error && (
        <p id={`${inputId}-error`} role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
    </section>
  );
}

/** 배치와 검토 가능 상태의 판단은 호출 화면이 소유한다. */
export function CandidateReviewActions({
  decision,
  disabled = false,
  approveDisabled = false,
  onReview,
}: {
  decision?: ReviewDecision | null;
  disabled?: boolean;
  approveDisabled?: boolean;
  onReview: (decision: ReviewDecision) => void;
}) {
  const busy = decision != null;

  return (
    <>
      <Button
        type="button"
        variant="outline"
        disabled={disabled || busy}
        onClick={() => onReview("REJECTED")}
      >
        {decision === "REJECTED" ? (
          <Loader2 className="size-4 animate-spin" />
        ) : (
          <X className="size-4" />
        )}
        {decision === "REJECTED" ? "반려 중…" : "반려"}
      </Button>
      <Button
        type="button"
        disabled={disabled || busy || approveDisabled}
        onClick={() => onReview("ACTIVE")}
      >
        {decision === "ACTIVE" ? (
          <Loader2 className="size-4 animate-spin" />
        ) : (
          <Check className="size-4" />
        )}
        {decision === "ACTIVE" ? "승인 중…" : "승인"}
      </Button>
    </>
  );
}

export function CandidateReviewResult({ data }: { data: CandidateDetail }) {
  return (
    <section className="space-y-2 text-sm" aria-label="검토 결과">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">검토 결과</h3>
        <StatusBadge tone={candidateStatusTone(data.status)}>
          {STATUS_LABEL[data.status]}
        </StatusBadge>
      </div>
      <p className="text-muted-foreground text-xs">
        {data.reviewed_by || "검토자 미기록"} · {formatWhen(data.reviewed_at)}
      </p>
      <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">
        {data.review_comment || "등록된 검토 의견이 없습니다."}
      </p>
    </section>
  );
}
