"use client";

import { ArrowLeft, ArrowRight, ChevronLeft, ChevronRight, FileSearch } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { TooltipProvider } from "@/components/ui/tooltip";
import type { CandidateRef } from "@/lib/api/candidates";
import { cn } from "@/lib/utils";
import { CandidateReviewDetail } from "./candidate-review-detail";
import { CandidateReviewList } from "./candidate-review-list";
import type { CandidateReviewState } from "./review-model";
import { useCandidateReview } from "./use-candidate-review";

/** 하나의 작업 영역 안에서 목록 선택과 상세 검토를 이어 간다. */
export function CandidateReviewView({
  jobId,
  live = false,
  onReviewStateChange,
}: {
  jobId: number;
  live?: boolean;
  onReviewStateChange?: (state: CandidateReviewState) => void;
}) {
  const review = useCandidateReview({ jobId, live, onReviewStateChange });
  const { focused, focusedIndex, items, locked } = review;
  const [mobilePanel, setMobilePanel] = useState<"list" | "detail">("list");
  const detailId = `job-${jobId}-candidate-detail`;

  async function choose(item: CandidateRef) {
    if (await review.choose(item)) setMobilePanel("detail");
  }

  const navigation = (
    <div className="flex shrink-0 items-center gap-1" aria-label="후보 이동">
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label="이전 후보"
        title="이전 후보"
        disabled={locked || focusedIndex <= 0}
        onClick={() => void choose(items[focusedIndex - 1]!)}
      >
        <ChevronLeft className="size-4" />
      </Button>
      <span
        className="text-muted-foreground text-xs tabular-nums"
        aria-live="polite"
        title={
          focused && focusedIndex < 0
            ? "현재 목록에서 제외된 후보입니다. 이 후보를 계속 검토할 수 있습니다."
            : undefined
        }
      >
        {focused && focusedIndex < 0 ? "목록 외 후보" : `${focusedIndex + 1} / ${items.length}`}
      </span>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label="다음 후보"
        title="다음 후보"
        disabled={locked || focusedIndex < 0 || focusedIndex >= items.length - 1}
        onClick={() => void choose(items[focusedIndex + 1]!)}
      >
        <ChevronRight className="size-4" />
      </Button>
    </div>
  );

  return (
    <TooltipProvider>
      <section
        aria-label="현재 작업의 거버넌스 후보 검토"
        className="bg-card min-w-0 overflow-hidden rounded-xl border"
      >
        <div className="flex items-center gap-2 border-b p-2 lg:hidden">
          <Button
            type="button"
            variant={mobilePanel === "list" ? "secondary" : "ghost"}
            size="sm"
            disabled={locked}
            aria-pressed={mobilePanel === "list"}
            onClick={() => setMobilePanel("list")}
          >
            <ArrowLeft className="size-3.5" /> 후보 목록
          </Button>
          <Button
            type="button"
            variant={mobilePanel === "detail" ? "secondary" : "ghost"}
            size="sm"
            disabled={!focused || locked}
            aria-pressed={mobilePanel === "detail"}
            onClick={() => setMobilePanel("detail")}
          >
            후보 상세 <ArrowRight className="size-3.5" />
          </Button>
        </div>
        <div className="grid min-w-0 lg:h-[clamp(640px,calc(100dvh-220px),1100px)] lg:grid-cols-[minmax(320px,0.34fr)_minmax(0,0.66fr)]">
          <CandidateReviewList
            review={review}
            detailId={detailId}
            onSelect={(item) => void choose(item)}
            className={mobilePanel === "detail" ? "hidden lg:flex" : "flex"}
          />
          <div
            id={detailId}
            className={cn(
              "min-h-0 min-w-0 flex-col",
              mobilePanel === "list" ? "hidden lg:flex" : "flex",
            )}
          >
            {focused ? (
              <CandidateReviewDetail
                key={review.detailKey}
                item={focused}
                jobId={jobId}
                navigation={navigation}
                onReviewed={review.reviewed}
                onProposalSaved={review.proposalSaved}
                onReviewStateChange={review.reviewStateChanged}
              />
            ) : (
              <div className="flex h-full min-h-80 flex-col items-center justify-center gap-3 p-6 text-center">
                <FileSearch className="text-muted-foreground size-8" aria-hidden="true" />
                <h2 className="text-sm font-medium">후보 상세</h2>
                <p className="text-muted-foreground text-xs">
                  목록에서 후보를 선택하면 제안 내용과 발견 근거를 확인할 수 있습니다.
                </p>
              </div>
            )}
          </div>
        </div>
      </section>
    </TooltipProvider>
  );
}
