"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useEffect, useId, useState, type ReactNode } from "react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { StatusBadge } from "@/components/ardp/status-badge";
import { CandidateEvidenceList } from "@/components/governance/candidates/candidate-evidence";
import {
  KIND_LABEL,
  STATUS_LABEL,
  candidateStatusTone,
} from "@/components/governance/candidates/candidate-labels";
import { CandidateProposalSection } from "@/components/governance/candidates/candidate-proposal-editor";
import {
  CandidateReviewActions,
  CandidateReviewComment,
  CandidateReviewResult,
} from "@/components/governance/candidates/candidate-review-controls";
import { useCandidateDecision } from "@/components/governance/candidates/use-candidate-decision";
import { useCandidateEditor } from "@/components/governance/candidates/use-candidate-editor";
import { Skeleton } from "@/components/ui/skeleton";
import type { CandidateRef } from "@/lib/api/candidates";
import { getDomainLabel } from "@/lib/domains";
import { formatWhen } from "@/lib/format";
import { candidateQueryOptions } from "@/lib/queries/candidates";
import { domainsQueryOptions } from "@/lib/queries/domains";
import type { CandidateReviewState } from "./review-model";

/** 관리 화면과 같은 상세 UI를 사용하며 Job의 연속 검토 배치만 담당한다. */
export function CandidateReviewDetail({
  item,
  jobId,
  navigation,
  onReviewed,
  onProposalSaved,
  onReviewStateChange,
}: {
  item: CandidateRef;
  jobId: number;
  navigation: ReactNode;
  onReviewed: (item: CandidateRef) => void;
  onProposalSaved: (item: CandidateRef) => void;
  onReviewStateChange: (state: CandidateReviewState) => void;
}) {
  const [page, setPage] = useState(1);
  const query = useQuery({
    ...candidateQueryOptions(item, page),
    placeholderData: keepPreviousData,
  });
  const domains = useQuery(domainsQueryOptions);
  const data = query.data;
  const editor = useCandidateEditor({
    item,
    data,
    blocked: query.isFetching,
    onSaved: () => onProposalSaved(item),
  });
  const decision = useCandidateDecision({
    item,
    data,
    blocked: query.isFetching || editor.editing || editor.busy,
    onReviewed: () => onReviewed(item),
  });
  const titleId = useId();
  const busy = editor.busy || decision.busy;
  const dirty = editor.editing || decision.dirty;

  useEffect(() => {
    onReviewStateChange({ busy, dirty });
  }, [busy, dirty, onReviewStateChange]);
  useEffect(() => () => onReviewStateChange({ busy: false, dirty: false }), [onReviewStateChange]);

  return (
    <section
      aria-labelledby={titleId}
      aria-busy={query.isFetching || busy}
      className="flex min-h-0 min-w-0 flex-col lg:h-full"
    >
      <header className="flex min-h-14 shrink-0 flex-wrap items-center justify-between gap-2 border-b px-4 py-2.5">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h3 id={titleId} className="text-sm font-semibold">
            후보 상세
          </h3>
          <span className="text-muted-foreground text-xs">
            {KIND_LABEL[item.candidate_type]} · #{item.subject_id}
          </span>
          {data && !query.isError && (
            <StatusBadge tone={candidateStatusTone(data.status)}>
              {STATUS_LABEL[data.status]}
            </StatusBadge>
          )}
        </div>
        {navigation}
      </header>
      {query.isPending ? (
        <div className="space-y-5 p-5" role="status">
          <span className="sr-only">후보 상세를 불러오는 중입니다.</span>
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="h-36 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      ) : query.isError || !data ? (
        <div className="p-5">
          <ErrorRetry
            message={query.error?.message ?? "후보 상세를 불러오지 못했습니다."}
            onRetry={() => void query.refetch()}
          />
        </div>
      ) : (
        <>
          <div
            className="min-h-0 flex-1 space-y-5 px-5 py-4 lg:overflow-y-auto"
            data-candidate-detail-scroll
          >
            {data.job_ids.length > 1 && (
              <p className="text-muted-foreground border-l-2 pl-3 text-xs leading-5">
                {data.job_ids.length}개 작업에서 발견된 후보입니다. 제안 수정과 검토 결과는 연결된
                모든 작업에 공통으로 적용됩니다.
              </p>
            )}
            <CandidateProposalSection
              data={data}
              domainLabel={getDomainLabel(domains.data, data.domain_cd)}
              editor={editor}
              disabled={decision.busy || query.isFetching}
            />
            <CandidateEvidenceList
              data={data}
              currentJobId={jobId}
              page={page}
              onPage={setPage}
              disabled={busy || query.isFetching}
              isFetching={query.isFetching}
            />
            {data.status === "CANDIDATE" ? (
              <div className="border-t pt-4">
                <CandidateReviewComment
                  value={decision.comment}
                  onChange={decision.changeComment}
                  error={decision.error}
                  required={decision.commentRequired}
                  disabled={busy}
                  inputRef={decision.commentRef}
                />
                {data.evidence_count === 0 && (
                  <p className="text-status-review mt-2 text-xs">
                    발견 근거가 없는 후보는 승인할 수 없습니다.
                  </p>
                )}
              </div>
            ) : (
              <CandidateReviewResult data={data} />
            )}
          </div>
          {data.status === "CANDIDATE" && (
            <footer className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t px-4 py-3">
              <p className="text-muted-foreground mr-auto text-xs">
                최근 변경 <time dateTime={data.updated_at}>{formatWhen(data.updated_at)}</time>
              </p>

              <CandidateReviewActions
                decision={decision.decision}
                disabled={busy || editor.editing || query.isFetching}
                approveDisabled={data.evidence_count === 0}
                onReview={(next) => void decision.review(next)}
              />
            </footer>
          )}
        </>
      )}
    </section>
  );
}
