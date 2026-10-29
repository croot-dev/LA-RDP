"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { StatusBadge } from "@/components/ardp/status-badge";
import { CandidateEvidenceList } from "@/components/governance/candidates/candidate-evidence";
import {
  candidateStatusTone,
  KIND_LABEL,
  STATUS_LABEL,
} from "@/components/governance/candidates/candidate-labels";
import { CandidateProposalSection } from "@/components/governance/candidates/candidate-proposal-editor";
import {
  CandidateReviewActions,
  CandidateReviewComment,
  CandidateReviewResult,
} from "@/components/governance/candidates/candidate-review-controls";
import { useCandidateDecision } from "@/components/governance/candidates/use-candidate-decision";
import { useCandidateEditor } from "@/components/governance/candidates/use-candidate-editor";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useConfirm } from "@/hooks/use-confirm";
import type { CandidateRef } from "@/lib/api/candidates";
import { getDomainLabel } from "@/lib/domains";
import { formatWhen } from "@/lib/format";
import { candidateQueryOptions } from "@/lib/queries/candidates";
import { domainsQueryOptions } from "@/lib/queries/domains";

export function CandidateDetailDialog({
  item,
  onReviewed,
  onClose,
}: {
  item: CandidateRef;
  onReviewed: () => void;
  onClose: () => void;
}) {
  const [page, setPage] = useState(1);
  const query = useQuery(candidateQueryOptions(item, page));
  const domains = useQuery(domainsQueryOptions);
  const confirm = useConfirm();
  const data = query.data;
  const editor = useCandidateEditor({ item, data, blocked: query.isFetching });
  const decision = useCandidateDecision({
    item,
    data,
    blocked: query.isFetching || editor.editing || editor.busy,
    onReviewed,
  });
  const busy = editor.busy || decision.busy;
  const close = async () => {
    if (busy) return;
    if (
      (editor.editing || decision.dirty) &&
      !(await confirm({
        title: "작성 중인 내용을 버리시겠습니까?",
        description: "저장하지 않은 수정 내용과 검토 의견이 사라집니다.",
        confirmLabel: "닫기",
      }))
    )
      return;
    onClose();
  };

  return (
    <DetailPageContainer
      open
      onClose={() => void close()}
      title="후보 상세"
      description={
        data && !query.isError ? (
          <span className="block text-xs">
            <span className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <span className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary">{KIND_LABEL[data.candidate_type]}</Badge>
                <span>후보 #{data.subject_id}</span>
                <StatusBadge tone={candidateStatusTone(data.status)}>
                  {STATUS_LABEL[data.status]}
                </StatusBadge>
              </span>
              <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="break-words">
                  {data.job_ids.length
                    ? data.job_ids.map((id) => `작업 #${id}`).join(" · ")
                    : "연결된 작업 없음"}
                </span>
                <time dateTime={data.updated_at} className="whitespace-nowrap">
                  최근 변경 {formatWhen(data.updated_at, { precision: "minute" })}
                </time>
              </span>
            </span>
            {data.job_ids.length > 1 && (
              <span className="mt-2 block leading-5">
                제안 내용 수정과 검토 결과는 이 후보를 참조하는 모든 작업에 공통으로 적용됩니다.
              </span>
            )}
          </span>
        ) : undefined
      }
      busy={busy}
      footerStart={
        <Button variant="outline" onClick={() => void close()}>
          닫기
        </Button>
      }
      footer={
        !query.isError &&
        data?.status === "CANDIDATE" && (
          <CandidateReviewActions
            decision={decision.decision}
            disabled={busy || editor.editing || query.isFetching}
            approveDisabled={data.evidence_count === 0}
            onReview={(value) => void decision.review(value)}
          />
        )
      }
    >
      {query.isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-7 w-40" />
          <Skeleton className="h-64 w-full" />
        </div>
      ) : query.isError || !data ? (
        <div role="alert" className="space-y-3 text-sm">
          <p>{query.error?.message ?? "후보를 불러오지 못했습니다."}</p>
          <Button variant="outline" onClick={() => void query.refetch()}>
            다시 시도
          </Button>
        </div>
      ) : (
        <>
          <div className="space-y-6">
            <CandidateProposalSection
              data={data}
              domainLabel={getDomainLabel(domains.data, data.domain_cd)}
              editor={editor}
              disabled={query.isFetching || decision.busy}
            />

            <CandidateEvidenceList
              data={data}
              page={page}
              onPage={setPage}
              disabled={busy}
              isFetching={query.isFetching}
            />

            {data.status !== "CANDIDATE" && <CandidateReviewResult data={data} />}
          </div>

          {data.status === "CANDIDATE" && (
            <div className="space-y-3">
              <CandidateReviewComment
                value={decision.comment}
                onChange={decision.changeComment}
                error={decision.error}
                required={decision.commentRequired}
                disabled={busy}
                inputRef={decision.commentRef}
              />
              {editor.editing && (
                <p className="text-muted-foreground text-xs">
                  수정을 저장하거나 취소한 뒤 검토 결과를 선택해 주세요.
                </p>
              )}
            </div>
          )}
        </>
      )}
    </DetailPageContainer>
  );
}
