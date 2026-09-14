"use client";

import { Check, CircleAlert, CircleDashed, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { Fragment } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import type { JobPipelineDetails, JobRow, StageStatus } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

import { connectorKind, stageBadge, STAGE_LABEL, type JobTone } from "./job-view";

const TONE: Record<JobTone, string> = {
  running: "bg-status-running/10 text-status-running",
  success: "bg-status-success/10 text-status-success",
  error: "bg-status-error-subtle text-status-error",
  waiting: "bg-muted text-muted-foreground",
  review: "bg-status-review-subtle text-status-review",
};
const ICON = {
  DRAFT: CircleDashed,
  RUNNING: LoaderCircle,
  DONE: Check,
  FAILED: CircleAlert,
  CANCELED: CircleDashed,
};

/** 같은 단계 데이터를 확장형 요약과 목록형 아이콘으로 표시한다. */
export function JobPipeline({
  job,
  details,
  compact = false,
  pending = false,
}: {
  job: JobRow;
  details?: JobPipelineDetails;
  compact?: boolean;
  pending?: boolean;
}) {
  if (job.stages.length === 0)
    return <p className="text-muted-foreground text-xs">파이프라인 준비 중</p>;
  return (
    <ol
      className={cn("flex items-center", compact ? "w-max py-2" : "overflow-x-auto py-4")}
      aria-label="파이프라인 단계"
    >
      {job.stages.map((stage, index) => {
        const detail = details?.stages.find((item) => item.id === stage.id);
        const status = detail?.status ?? stage.status;
        const badge = stageBadge(stage, job.status, detail);
        const Icon = ICON[status];
        const label = STAGE_LABEL[stage.id] ?? stage.id;
        const count = detail?.counts;
        const description = `${label}: ${badge.label}${detail ? `, 진행률 ${detail.percent}%` : ""}${count?.total != null ? `, 완료 ${count.completed.toLocaleString()} / ${count.total.toLocaleString()}` : ""}`;
        const previous = job.stages[index - 1];
        const previousStatus = previous
          ? (details?.stages.find((item) => item.id === previous.id)?.status ?? previous.status)
          : undefined;
        return (
          <Fragment key={stage.id}>
            {previousStatus ? (
              <PipelineConnector
                previousStatus={previousStatus}
                count={count?.requested ?? null}
                compact={compact}
                label={label}
              />
            ) : null}
            <li className={cn(compact ? "shrink-0" : "min-w-28 flex-1")}>
              <Link
                href={`/jobs/${job.job_id}?step=${encodeURIComponent(stage.id)}`}
                title={description}
                aria-label={description}
                className={cn(
                  "focus-visible:ring-ring flex rounded-lg outline-none focus-visible:ring-2",
                  compact
                    ? "items-center justify-center"
                    : "hover:bg-muted/50 items-start gap-3 px-1 py-2",
                )}
              >
                <span
                  className={cn(
                    "flex shrink-0 items-center justify-center rounded-full",
                    TONE[badge.tone],
                    compact ? "size-6" : "size-10",
                  )}
                >
                  <Icon
                    aria-hidden="true"
                    className={cn(
                      compact ? "size-3.5" : "size-5",
                      status === "RUNNING" && "animate-spin",
                    )}
                  />
                </span>
                {!compact ? (
                  <div className="min-w-0 space-y-1">
                    <p className="whitespace-nowrap text-xs font-medium">{label}</p>
                    {detail ? (
                      <>
                        <p
                          className={cn(
                            "text-lg font-semibold tabular-nums leading-6",
                            status === "FAILED" && "text-status-error",
                          )}
                        >
                          {detail.percent}%
                        </p>
                        {count?.total != null ? (
                          <p className="text-muted-foreground whitespace-nowrap text-[11px] tabular-nums">
                            {count.completed.toLocaleString()} / {count.total.toLocaleString()}
                          </p>
                        ) : null}
                      </>
                    ) : pending ? (
                      <Skeleton className="h-6 w-12" />
                    ) : (
                      <p className="text-muted-foreground text-xs">{badge.label}</p>
                    )}
                  </div>
                ) : null}
              </Link>
            </li>
          </Fragment>
        );
      })}
    </ol>
  );
}

function PipelineConnector({
  previousStatus,
  count,
  compact,
  label,
}: {
  previousStatus: StageStatus;
  count: number | null;
  compact: boolean;
  label: string;
}) {
  const kind = connectorKind(previousStatus, count);
  return (
    <li
      className={cn(
        "relative flex shrink-0 items-center justify-center",
        compact ? "h-7 min-w-6" : "h-10 min-w-8",
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          "absolute inset-x-0 h-px",
          kind === "blocked"
            ? "bg-status-error/40"
            : kind === "queued"
              ? "bg-status-running/40"
              : kind === "done"
                ? "bg-status-success/40"
                : "bg-border",
        )}
      />
      {count !== null && count > 0 ? (
        <span
          title={`${label} 대기 Queue ${count.toLocaleString()}건`}
          aria-label={`${label} 대기 Queue ${count.toLocaleString()}건`}
          className="bg-card text-muted-foreground relative mx-1 rounded-full border px-1.5 py-0.5 text-[10px] tabular-nums leading-3"
        >
          {count.toLocaleString()}
        </span>
      ) : null}
    </li>
  );
}
