"use client";

import { Diamond, ShieldCheck, TriangleAlert } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { JobAction, JobPresentation } from "./job-view";

/** {@link JobCardActions} 의 props. */
export interface JobCardActionsProps {
  /** 조치 판단에 필요한 최소 범위. 상세 수치 불필요 */
  job: Pick<JobPresentation, "issues" | "scan">;
  failureSummary?: string | null;
  compact?: boolean;
  /** 버튼 선택 시 호출. 버튼별 콜백을 두지 않기 위한 단일 진입점 */
  onAction: (action: JobAction) => void;
}

/**
 * 카드 하단 조치 영역.
 *
 * @remarks
 * 오류·스캔·이슈 세 갈래 중 하나만 배타적으로 노출. 동시에 노출하면 즉시 눌러야 할
 * 항목이 묻히기 때문.
 *
 * 접힌 카드에서도 동일하게 노출 — 조치 대상 Job 을 찾으려 카드를 하나씩 펼쳐야 하는
 * 상황 방지.
 */
export function JobCardActions({
  job,
  failureSummary,
  compact = false,
  onAction,
}: JobCardActionsProps) {
  const {
    error,
    failed_files: failedFiles,
    governance_reviews: governanceReviews,
  } = job.issues ?? { error: null, failed_files: 0, governance_reviews: 0 };

  if (compact) {
    const errorMessage = [error, failureSummary].filter(Boolean).join(" · ");
    return (
      <div className="flex items-center gap-1">
        {errorMessage ? (
          <Button
            type="button"
            variant="ghost"
            size="xs"
            title={errorMessage}
            aria-label={`오류 상세: ${errorMessage}`}
            className="text-status-error h-6 gap-1 px-1.5 text-xs"
            onClick={() => onAction("error-detail")}
          >
            <TriangleAlert className="size-3.5" />
            오류
          </Button>
        ) : job.scan ? (
          <>
            <Button
              type="button"
              variant="ghost"
              size="xs"
              className="h-6 px-1.5 text-xs"
              onClick={() => onAction("stop-scan")}
            >
              스캔 중단
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="xs"
              className="h-6 px-1.5 text-xs"
              onClick={() => onAction("scan-detail")}
            >
              스캔 상세
            </Button>
          </>
        ) : (
          <>
            {failedFiles > 0 ? (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                title={`실패 파일 ${failedFiles.toLocaleString()}건`}
                className="text-status-error h-6 gap-1 px-1.5 text-xs"
                onClick={() => onAction("failed-files")}
              >
                <TriangleAlert className="size-3.5" />
                실패 {failedFiles.toLocaleString()}
              </Button>
            ) : null}
            {governanceReviews > 0 ? (
              <Button
                type="button"
                variant="ghost"
                size="xs"
                title={`Governance 후보 검토 ${governanceReviews.toLocaleString()}건`}
                className="text-status-review h-6 gap-1 px-1.5 text-xs"
                onClick={() => onAction("review")}
              >
                <ShieldCheck className="size-3.5" />
                검토 {governanceReviews.toLocaleString()}
              </Button>
            ) : null}
          </>
        )}
      </div>
    );
  }

  if (error || failureSummary) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="status"
          className="bg-status-error-subtle text-status-error flex min-w-0 max-w-full items-center gap-2 rounded-md px-3 py-2.5 text-xs"
        >
          <TriangleAlert className="size-4 shrink-0" />
          <p className="min-w-0 overflow-x-auto whitespace-nowrap leading-5">
            <span className="font-medium">{error || "일부 파일 처리 실패"}</span>
            {failureSummary ? <span> · {failureSummary}</span> : null}
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          className="text-status-error border-status-error"
          onClick={() => onAction("error-detail")}
        >
          오류 상세
        </Button>
      </div>
    );
  }

  // 스캔은 상태가 아니라 스캔 정보 보유 여부로 판단.
  if (job.scan) {
    return (
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" variant="outline" onClick={() => onAction("stop-scan")}>
          스캔 중단
        </Button>
        <Button type="button" onClick={() => onAction("scan-detail")}>
          스캔 상세 보기
        </Button>
      </div>
    );
  }

  if (failedFiles === 0 && governanceReviews === 0) return null;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap gap-2">
        {failedFiles > 0 ? (
          <span className="bg-status-error-subtle text-status-error flex items-center gap-2 rounded-md px-3 py-2 text-xs font-semibold">
            <TriangleAlert className="size-4" />
            실패 파일 {failedFiles}건
          </span>
        ) : null}
        {governanceReviews > 0 ? (
          <span className="bg-status-review-subtle text-status-review flex items-center gap-2 rounded-md px-3 py-2 text-xs font-semibold">
            <Diamond className="size-3.5 fill-current" />
            Governance 검토 {governanceReviews}건
          </span>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-2">
        {failedFiles > 0 ? (
          <Button
            type="button"
            variant="outline"
            className="text-status-error border-status-error"
            onClick={() => onAction("failed-files")}
          >
            실패 내역
          </Button>
        ) : null}
        {governanceReviews > 0 ? (
          <Button
            type="button"
            className="bg-status-review hover:bg-status-review/90"
            onClick={() => onAction("review")}
          >
            후보 검토
          </Button>
        ) : null}
      </div>
    </div>
  );
}
