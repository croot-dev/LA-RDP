"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCheck, ChevronRight, RefreshCw, Search } from "lucide-react";
import { useEffect, useRef, type Ref } from "react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Pagination } from "@/components/ardp/pagination";
import { KIND_LABEL, STATUS_LABEL } from "@/components/governance/candidates/candidate-labels";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { candidateKey, type Candidate, type CandidateRef } from "@/lib/api/candidates";
import { getDomainLabel } from "@/lib/domains";
import { formatWhen } from "@/lib/format";
import { domainsQueryOptions } from "@/lib/queries/domains";
import { cn } from "@/lib/utils";
import { REVIEW_PAGE_SIZE, REVIEW_STATUSES, type ReviewFilters } from "./review-model";
import type { CandidateReviewController } from "./use-candidate-review";

/** 목록의 검색·상태 필터와 후보 항목, 페이지 이동을 표시한다. */
export function CandidateReviewList({
  review,
  detailId,
  onSelect,
  className,
}: {
  review: CandidateReviewController;
  detailId: string;
  onSelect: (item: CandidateRef) => void;
  className?: string;
}) {
  const { query, filters, items, focusedKey, locked, hasFilters, changeFilters } = review;
  const domains = useQuery(domainsQueryOptions);
  const selectedButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (window.matchMedia("(min-width: 1024px)").matches)
      selectedButton.current?.scrollIntoView({ block: "nearest" });
  }, [focusedKey]);

  return (
    <section
      aria-label="후보 목록"
      className={cn("bg-muted/15 min-h-0 min-w-0 flex-col lg:border-r", className)}
    >
      <div className="shrink-0 border-b">
        <div className="flex min-h-14 items-center justify-between gap-2 border-b px-4 py-2.5">
          <h2 className="text-sm font-semibold">후보 목록</h2>
          <Button
            type="button"
            variant="ghost"
            size="icon-sm"
            title="목록 새로고침"
            aria-label="후보 목록 새로고침"
            disabled={locked || query.isFetching}
            onClick={() => void query.refetch()}
          >
            <RefreshCw className={cn("size-4", query.isFetching && "animate-spin")} />
          </Button>
        </div>
        <div
          role="group"
          aria-label="후보 검토 상태"
          className="mx-4 flex flex-wrap gap-x-4 gap-y-1 border-b"
        >
          {REVIEW_STATUSES.map((status) => (
            <button
              key={status}
              type="button"
              aria-pressed={filters.status === status}
              disabled={locked}
              onClick={() => void changeFilters({ status })}
              className={cn(
                "focus-visible:ring-ring -mb-px flex items-center gap-1.5 border-b-2 py-2 text-xs outline-none focus-visible:ring-2 disabled:opacity-50",
                filters.status === status
                  ? "border-primary text-primary font-semibold"
                  : "text-muted-foreground hover:text-foreground border-transparent",
              )}
            >
              {STATUS_LABEL[status]}{" "}
              <span className="tabular-nums">
                {query.data?.counts[status]?.toLocaleString("ko-KR") ?? "—"}
              </span>
            </button>
          ))}
        </div>
        <div className="p-3">
          <CandidateSearch review={review} />
        </div>
      </div>
      <div className="min-h-0 flex-1 lg:overflow-y-auto" aria-busy={query.isFetching}>
        {query.isPending ? (
          <div aria-label="후보 목록 조회 중" className="space-y-2 p-3">
            {Array.from({ length: 4 }, (_, index) => (
              <Skeleton key={index} className="h-20 w-full" />
            ))}
          </div>
        ) : query.isError ? (
          <ErrorRetry
            variant="inline"
            message={query.error.message}
            onRetry={() => void query.refetch()}
          />
        ) : !items.length ? (
          <div
            role="status"
            className="flex min-h-64 flex-col items-center justify-center gap-3 px-4 text-center"
          >
            <CheckCheck className="text-muted-foreground size-7" aria-hidden="true" />
            <p className="text-sm font-medium">
              {hasFilters
                ? "조건에 맞는 후보가 없습니다."
                : `${STATUS_LABEL[filters.status]} 후보가 없습니다.`}
            </p>
            <p className="text-muted-foreground text-xs">
              {hasFilters
                ? "검색어나 유형을 변경해 보세요."
                : "다른 검토 상태를 선택하거나 목록을 새로고침해 주세요."}
            </p>
          </div>
        ) : (
          <ul className="divide-y">
            {items.map((item) => (
              <li key={candidateKey(item)}>
                <CandidateReviewCard
                  item={item}
                  selected={candidateKey(item) === focusedKey}
                  buttonRef={candidateKey(item) === focusedKey ? selectedButton : undefined}
                  locked={locked}
                  detailId={detailId}
                  domainLabel={getDomainLabel(domains.data, item.domain_cd)}
                  onSelect={onSelect}
                />
              </li>
            ))}
          </ul>
        )}
      </div>
      {query.isSuccess && (
        <div className="shrink-0 border-t px-4 py-3">
          <Pagination
            page={filters.page}
            pageSize={REVIEW_PAGE_SIZE}
            total={query.data.total}
            unit="건"
            jumpable={false}
            disabled={locked || query.isFetching}
            onPage={(page) => void changeFilters({ page })}
          />
        </div>
      )}
    </section>
  );
}

function CandidateSearch({ review }: { review: CandidateReviewController }) {
  const { filters, input, setInput, locked, changeFilters } = review;
  return (
    <form
      className="flex min-w-0 items-center gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        void changeFilters({ query: input.trim() });
      }}
    >
      <Select
        value={filters.kind}
        onValueChange={(kind) => void changeFilters({ kind: kind as ReviewFilters["kind"] })}
        disabled={locked}
      >
        <SelectTrigger className="w-24 shrink-0 text-xs sm:w-28" aria-label="후보 유형">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="ALL">유형 전체</SelectItem>
          {Object.entries(KIND_LABEL).map(([value, label]) => (
            <SelectItem key={value} value={value}>
              {label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <div className="relative min-w-0 flex-1">
        <Search
          className="text-muted-foreground pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2"
          aria-hidden="true"
        />
        <Input
          value={input}
          disabled={locked}
          onChange={(event) => setInput(event.target.value)}
          aria-label="후보명, 제안 내용 또는 대상 용어 검색"
          placeholder="후보명 · 제안 내용 · 대상 용어"
          className="pl-8 text-xs"
        />
      </div>
      <Button type="submit" variant="outline" disabled={locked} className="shrink-0 px-3">
        검색
      </Button>
    </form>
  );
}

function CandidateReviewCard({
  item,
  selected,
  buttonRef,
  locked,
  detailId,
  domainLabel,
  onSelect,
}: {
  item: Candidate;
  selected: boolean;
  buttonRef?: Ref<HTMLButtonElement>;
  locked: boolean;
  detailId: string;
  domainLabel: string;
  onSelect: (item: CandidateRef) => void;
}) {
  const title =
    item.candidate_type === "EXPRESSION" && item.target_term_nm
      ? `${item.discovered_text} → ${item.target_term_nm}`
      : item.discovered_text;
  const proposedAt = formatWhen(item.proposed_at, { precision: "minute", fallback: "일시 미기록" });
  return (
    <button
      ref={buttonRef}
      type="button"
      aria-pressed={selected}
      aria-controls={detailId}
      disabled={locked}
      onClick={() => onSelect(item)}
      className={cn(
        "focus-visible:ring-ring w-full min-w-0 space-y-1 px-4 py-2.5 text-left outline-none transition-colors focus-visible:ring-2 focus-visible:ring-inset disabled:cursor-wait",
        selected ? "bg-primary/7 shadow-[inset_3px_0_0_0_var(--primary)]" : "hover:bg-muted/50",
      )}
    >
      <span className="mb-1 flex min-w-0 items-center gap-2">
        <Badge variant="secondary" className="h-5 shrink-0 px-1.5 text-[10px]">
          {KIND_LABEL[item.candidate_type]}
        </Badge>
        <span className="min-w-0 flex-1 truncate text-[13px] font-semibold" title={title}>
          {title}
        </span>
        <ChevronRight
          className={cn("size-4 shrink-0", selected ? "text-primary" : "text-muted-foreground/50")}
          aria-hidden="true"
        />
      </span>
      <span
        className="text-muted-foreground mb-2 block truncate text-xs leading-4"
        title={item.proposal_detail ?? undefined}
      >
        {item.proposal_detail || "상세에서 제안 내용과 발견 근거를 확인하세요."}
      </span>
      <span className="text-muted-foreground flex min-w-0 items-center gap-2 text-[11px] leading-4">
        <span className="flex-1 shrink-0 truncate" title={domainLabel}>
          {domainLabel}
        </span>
        <span
          className="shrink-0 tabular-nums"
          title={`제안 ${proposedAt}`}
          aria-label={`제안 ${proposedAt}`}
        >
          {proposedAt}
        </span>
      </span>
    </button>
  );
}
