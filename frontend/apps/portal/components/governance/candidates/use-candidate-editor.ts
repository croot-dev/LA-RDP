"use client";

import { useRef, useState } from "react";
import { useToast } from "@/components/ardp/toast-provider";
import { updateCandidate, type CandidateDetail, type CandidateRef } from "@/lib/api/candidates";
import { useRefreshCandidates } from "@/lib/queries/candidates";

export interface CandidateProposalDraft {
  name: string;
  detail: string;
}

interface CandidateEditorOptions {
  item: CandidateRef;
  data?: CandidateDetail;
  blocked?: boolean;
  onSaved?: () => void;
}

/** 제안 내용의 편집과 저장만 담당한다. 검토 결정과 화면 이동은 호출자가 관리한다. */
export function useCandidateEditor({
  item,
  data,
  blocked = false,
  onSaved,
}: CandidateEditorOptions) {
  const refresh = useRefreshCandidates();
  const { toast } = useToast();
  const [draft, setDraft] = useState<CandidateProposalDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const saveLock = useRef(false);
  const canEdit =
    data?.status === "CANDIDATE" &&
    data.candidate_type !== "RULE" &&
    data.candidate_type === item.candidate_type &&
    data.subject_id === item.subject_id;

  function start() {
    if (!data || !canEdit || blocked || saveLock.current || draft) return;
    setError("");
    setDraft({
      name: data.discovered_text,
      detail:
        data.candidate_type === "TERM" ? (data.description ?? "") : (data.expression_type ?? ""),
    });
  }

  function cancel() {
    if (blocked || saveLock.current) return;
    setDraft(null);
    setError("");
  }

  function changeDraft(patch: Partial<CandidateProposalDraft>) {
    if (!canEdit || blocked || saveLock.current) return;
    setDraft((current) =>
      current
        ? {
            name: item.candidate_type === "TERM" ? current.name : (patch.name ?? current.name),
            detail: patch.detail ?? current.detail,
          }
        : null,
    );
  }

  async function save() {
    if (
      !canEdit ||
      !draft ||
      blocked ||
      saveLock.current ||
      !draft.name.trim() ||
      !draft.detail.trim()
    )
      return;
    saveLock.current = true;
    setBusy(true);
    setError("");
    try {
      // API가 용어 설명·표현 이름의 공백을 정리하고 표현 유형 코드는 그대로 전달한다.
      await updateCandidate(item, draft.name, draft.detail);
      await refresh();
      setDraft(null);
      onSaved?.();
      toast({
        type: "success",
        title: "제안 내용을 수정했습니다. 검토 결과는 별도로 선택해 주세요.",
      });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "수정하지 못했습니다.");
    } finally {
      saveLock.current = false;
      setBusy(false);
    }
  }

  return { draft, editing: draft !== null, busy, error, canEdit, start, cancel, changeDraft, save };
}

export type CandidateEditor = ReturnType<typeof useCandidateEditor>;
