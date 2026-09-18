"use client";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Card, CardContent } from "@/components/ui/card";
import type { JobRow } from "@/lib/api/jobs";
import { formatWhen } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ACCENT, JobProgress, useJobPresenter } from "./job-presenter";
import { focusLabel, type JobAction, type JobPresentation } from "./job-ui";

/** {@link JobCard} 의 props. */
export interface JobCardProps {
  job: JobRow;
  /** 서버 응답에 없는 보조 표시 데이터. 미지정 시 해당 영역 미렌더링 */
  presentation?: JobPresentation;
  onAction: (action: JobAction) => void;
}

/**
 * 확장형 Job 카드.
 *
 * @remarks
 * 목록형은 {@link JobListRow} 가 담당한다. 조회·조작은 {@link useJobPresenter} 가 공유하고
 * 여기서는 배치만 한다.
 */
export function JobCard({ job, presentation, onAction }: JobCardProps) {
  const {
    view,
    focus,
    progress,
    title,
    identity,
    updated,
    runButton,
    menu,
    actions,
    hasActions,
    pipeline,
    detailError,
  } = useJobPresenter({ job, presentation, compact: false, onAction });

  return (
    <Card className="relative overflow-hidden py-0 shadow-none">
      <span
        aria-hidden="true"
        className={cn("absolute inset-y-0 left-0 w-1", ACCENT[job.status])}
      />
      <CardContent className="space-y-2 px-5 py-3">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2 text-base">
              {title}
              <StatusBadge tone={view.tone}>{view.label}</StatusBadge>
            </div>
            <div className="text-muted-foreground flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
              <span>
                {job.created_at
                  ? formatWhen(job.created_at, { seconds: true })
                  : "생성 시각 미기록"}
              </span>
              <span aria-hidden="true">·</span>
              {identity}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-3">
            <span className="hidden sm:block">{updated}</span>
            <div className="flex items-center gap-1">
              {runButton}
              {menu}
            </div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1">
          <span className="text-xs font-medium">전체 진행률</span>
          <div className="min-w-40 flex-1">
            <JobProgress percent={progress} status={job.status} />
          </div>
          {presentation?.scan || !job.stages.some((stage) => stage.id === "ingest") ? (
            <span className="text-muted-foreground text-xs tabular-nums">
              대상 {job.file_count.toLocaleString()}건
            </span>
          ) : null}
        </div>
        {focus ? (
          <p className="text-muted-foreground text-xs">
            {focusLabel(job.status)} · {focus}
          </p>
        ) : null}
        {pipeline}
        {detailError}
        {hasActions ? <div className="border-t pt-2">{actions}</div> : null}
      </CardContent>
    </Card>
  );
}
