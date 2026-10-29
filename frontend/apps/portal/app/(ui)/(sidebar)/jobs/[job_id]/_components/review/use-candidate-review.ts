"use client";

import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useConfirm } from "@/hooks/use-confirm";
import { candidateKey, type CandidateRef } from "@/lib/api/candidates";
import { candidatesQueryOptions } from "@/lib/queries/candidates";
import { JOB_DETAILS_POLL_MS } from "@/lib/queries/jobs";
import {
  jobCandidateFilter,
  nextReviewCandidate,
  type CandidateReviewState,
  type ReviewFilters,
} from "./review-model";

const initialFilters: ReviewFilters = {
  status: "CANDIDATE",
  kind: "ALL",
  domain: null,
  query: "",
  page: 1,
};

/** Job 범위의 조회·선택과 작성 내용 보호, 검토 후 다음 후보 이동을 관리한다. */
export function useCandidateReview({
  jobId,
  live,
  onReviewStateChange,
}: {
  jobId: number;
  live: boolean;
  onReviewStateChange?: (state: CandidateReviewState) => void;
}) {
  const [filters, setFilters] = useState(initialFilters);
  const [input, setInput] = useState("");
  const [selected, setSelected] = useState<CandidateRef | null>(null);
  const [savedSelection, setSavedSelection] = useState<string | null>(null);
  const [selectionRevision, setSelectionRevision] = useState(0);
  const [reviewState, setReviewState] = useState<CandidateReviewState>({
    busy: false,
    dirty: false,
  });
  const confirm = useConfirm();
  const query = useQuery({
    ...candidatesQueryOptions(jobCandidateFilter(jobId, filters)),
    refetchOnWindowFocus: false,
    refetchInterval: live && !reviewState.busy && !reviewState.dirty ? JOB_DETAILS_POLL_MS : false,
    retry: false,
  });
  const items = query.data?.items ?? [];
  // 검토 저장 중 목록에서 사라져도 성공 콜백까지 상세를 유지한다.
  const focused = selected ?? items[0] ?? null;
  const focusedKey = focused ? candidateKey(focused) : null;
  const focusedIndex = items.findIndex((item) => candidateKey(item) === focusedKey);

  const reviewStateChanged = useCallback(
    (state: CandidateReviewState) => {
      setReviewState(state);
      onReviewStateChange?.(state);
    },
    [onReviewStateChange],
  );

  useEffect(() => {
    if (!query.isSuccess || reviewState.busy || reviewState.dirty) return;
    // 수정으로 검색 결과에서 빠져도 명시적으로 이동하거나 검토를 마칠 때까지 유지한다.
    if (selected && savedSelection === candidateKey(selected)) return;
    if (
      !selected ||
      !query.data.items.some((item) => candidateKey(item) === candidateKey(selected))
    )
      setSelected(query.data.items[0] ?? null);
  }, [query.data, query.isSuccess, selected, savedSelection, reviewState.busy, reviewState.dirty]);

  useEffect(() => {
    if (reviewState.busy || reviewState.dirty || !query.data) return;
    const last = Math.max(1, query.data.total_pages);
    if (filters.page > last) {
      if (!savedSelection) setSelected(null);
      setFilters((value) => ({ ...value, page: last }));
    }
  }, [filters.page, query.data, reviewState.busy, reviewState.dirty, savedSelection]);

  async function canChange() {
    if (reviewState.busy) return false;
    return (
      !reviewState.dirty ||
      (await confirm({
        title: "작성 중인 내용을 버리시겠습니까?",
        description:
          "저장하지 않은 제안 내용과 검토 의견은 사라집니다. 현재 후보의 검토 상태는 변경되지 않습니다.",
        confirmLabel: "이동",
      }))
    );
  }

  async function changeFilters(patch: Partial<ReviewFilters>) {
    if (!(await canChange())) return;
    setSavedSelection(null);
    setSelected(null);
    setSelectionRevision((value) => value + 1);
    setFilters((value) => ({ ...value, page: 1, ...patch }));
  }

  async function choose(item: CandidateRef) {
    if (candidateKey(item) !== focusedKey && !(await canChange())) return false;
    setSavedSelection(null);
    setSelected(item);
    return true;
  }

  function reviewed(item: CandidateRef) {
    setSavedSelection(null);
    setSelected(nextReviewCandidate(items, item));
  }

  function proposalSaved(item: CandidateRef) {
    setSavedSelection(candidateKey(item));
    setSelected(item);
  }

  return {
    filters,
    input,
    setInput,
    query,
    items,
    focused,
    focusedKey,
    focusedIndex,
    detailKey: `${focusedKey}:${selectionRevision}`,
    locked: reviewState.busy,
    hasFilters: Boolean(filters.query || filters.domain || filters.kind !== "ALL"),
    changeFilters,
    choose,
    reviewed,
    proposalSaved,
    reviewStateChanged,
  };
}

export type CandidateReviewController = ReturnType<typeof useCandidateReview>;
