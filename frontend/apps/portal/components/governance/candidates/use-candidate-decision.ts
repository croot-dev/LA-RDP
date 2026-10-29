"use client";

import { useEffect, useRef, useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import {
  reviewCandidate,
  type CandidateDetail,
  type CandidateRef,
  type ReviewDecision,
} from "@/lib/api/candidates";
import { useRefreshCandidates } from "@/lib/queries/candidates";

interface CandidateDecisionOptions {
  item: CandidateRef;
  data?: CandidateDetail;
  blocked?: boolean;
  onReviewed: () => void;
}

/** 후보 검토의 입력·중복 제출 방지·저장을 관리한다. 화면 전환 상태는 호출자가 관리한다. */
export function useCandidateDecision({
  item,
  data,
  blocked = false,
  onReviewed,
}: CandidateDecisionOptions) {
  const refresh = useRefreshCandidates();
  const { toast } = useToast();
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const [commentRequired, setCommentRequired] = useState(false);
  const [decision, setDecision] = useState<ReviewDecision | null>(null);
  const reviewLock = useRef(false);
  const commentRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (error && decision === null) commentRef.current?.focus();
  }, [error, decision]);

  function clearError() {
    setError("");
    setCommentRequired(false);
  }

  function changeComment(value: string) {
    setComment(value);
    if (commentRequired && value.trim()) clearError();
  }

  async function review(nextDecision: ReviewDecision) {
    if (!data || data.status !== "CANDIDATE" || blocked || reviewLock.current) return;
    if (nextDecision === "ACTIVE" && data.evidence_count === 0) return;
    const reviewComment = comment.trim();
    if (nextDecision === "REJECTED" && !reviewComment) {
      setCommentRequired(true);
      setError("반려 사유를 검토 의견에 입력해 주세요.");
      commentRef.current?.focus();
      return;
    }

    reviewLock.current = true;
    setDecision(nextDecision);
    clearError();
    try {
      await reviewCandidate(item, nextDecision, reviewComment);
      await refresh();
      setComment("");
      toast({
        type: "success",
        title: `후보를 ${nextDecision === "ACTIVE" ? "승인" : "반려"}했습니다.`,
      });
      onReviewed();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "검토 결과를 저장하지 못했습니다.");
    } finally {
      reviewLock.current = false;
      setDecision(null);
    }
  }

  return {
    comment,
    changeComment,
    error,
    clearError,
    commentRequired,
    decision,
    busy: decision !== null,
    dirty: comment.trim().length > 0,
    commentRef,
    review,
  };
}
