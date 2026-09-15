"use client";

import { useQuery } from "@tanstack/react-query";
import { Clock3, MoreVertical } from "lucide-react";
import Link from "next/link";
import { useRef } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { TableCell, TableRow } from "@/components/ui/table";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import { useSince } from "@/hooks/use-since";
import type { JobRow } from "@/lib/api/jobs";
import { formatWhen } from "@/lib/format";
import {
  isJobLive,
  jobDetailsQueryOptions,
  useDeleteJob,
  useStartJob,
  JOBS_POLL_MS,
} from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import { JobCardActions } from "./job-card-actions";
import { JobPipeline } from "./job-pipeline";
import { JobScanSummary } from "./job-scan-summary";
import {
  jobMenu,
  MENU_LABEL,
  STATE_VIEW,
  stageFailureSummary,
  focusDetail,
  focusLabel,
  type JobAction,
  type JobPresentation,
  type JobMenuItem,
} from "./job-view";

export type JobViewMode = "list" | "expanded";
export interface JobCardProps {
  job: JobRow;
  presentation?: JobPresentation;
  mode?: JobViewMode;
  onMenu: (item: JobMenuItem) => void;
  onAction: (action: JobAction) => void;
}
const ACCENT = {
  DRAFT: "bg-status-waiting",
  RUNNING: "bg-status-running",
  DONE: "bg-status-success",
  FAILED: "bg-status-error",
  CANCELED: "bg-status-waiting",
};

/** 목록형과 확장형이 조회·조작을 공유하고 표시 형식만 전환한다. */
export function JobCard({ job, presentation, mode = "expanded", onMenu, onAction }: JobCardProps) {
  const compact = mode === "list";
  const view = STATE_VIEW[job.status];
  const start = useStartJob();
  const remove = useDeleteJob();
  const starting = useRef(false);
  const { toast } = useToast();
  const confirm = useConfirm();
  async function runStart() {
    if (job.status !== "DRAFT" || starting.current) return;
    starting.current = true;
    try {
      await start.mutateAsync(job.job_id);
      toast({ type: "success", title: "Job을 시작했습니다.", description: job.title });
    } catch (cause) {
      toast({
        type: "error",
        title: "Job 시작에 실패했습니다.",
        description: messageOf(cause),
      });
    } finally {
      starting.current = false;
    }
  }

  async function runDelete() {
    if (remove.isPending) return;
    // 딸린 run 과 계보가 함께 사라진다. 되돌릴 수 없으므로 먼저 되묻는다.
    const approved = await confirm({
      title: "Job 삭제",
      description: `“${job.title}” 을 삭제하시겠습니까? 실행 이력이 함께 사라지며 복구할 수 없습니다.`,
      confirmLabel: "삭제",
      tone: "destructive",
    });
    if (!approved) return;
    try {
      await remove.mutateAsync(job.job_id);
      toast({ type: "success", title: "Job을 삭제했습니다.", description: job.title });
    } catch (cause) {
      toast({ type: "error", title: "Job 삭제에 실패했습니다.", description: messageOf(cause) });
    }
  }

  const live = isJobLive(job.status);
  // Queue는 상세 응답의 requested 값이다. 두 보기 모두 같은 캐시와 기존 API를 사용한다.
  const query = useQuery({
    ...jobDetailsQueryOptions(job.job_id, { enabled: job.stages.length > 0, live }),
    refetchInterval: live ? JOBS_POLL_MS : false,
    staleTime: JOBS_POLL_MS,
  });
  const pipelineDetails = query.data;
  const since = useSince(job.progress?.at, live);
  const focus = focusDetail(presentation?.currentStage, pipelineDetails);
  const failureSummary = stageFailureSummary(job.stages, pipelineDetails);
  const progress = job.progress?.percent;
  const title = (
    <Link href={`/jobs/${job.job_id}`} className="hover:text-primary break-words font-semibold">
      {job.title}
    </Link>
  );
  const identity = <span className="text-muted-foreground text-xs">JOB-{job.job_id}</span>;
  const updated = (
    <span className="text-muted-foreground flex items-center gap-1.5 whitespace-nowrap text-xs">
      <Clock3 className="size-3.5" aria-hidden="true" />
      {since ? `${since} 업데이트` : "업데이트 정보 없음"}
    </span>
  );
  const menu = (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm" aria-label={`${job.title} 메뉴`}>
          <MoreVertical />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-44 p-1">
        {jobMenu(job.status).map((item) => (
          <Button
            key={item}
            type="button"
            variant="ghost"
            className={cn(
              "w-full justify-start font-normal",
              (item === "draft" || item === "delete") && "text-status-error",
            )}
            disabled={
              (item === "start" && start.isPending) || (item === "delete" && remove.isPending)
            }
            onClick={() => {
              if (item === "start") return void runStart();
              if (item === "delete") return void runDelete();
              onMenu(item);
            }}
          >
            {item === "start" && start.isPending
              ? "실행 중…"
              : item === "delete" && remove.isPending
                ? "삭제 중…"
                : MENU_LABEL[item]}
          </Button>
        ))}
      </PopoverContent>
    </Popover>
  );
  const actions = (
    <JobCardActions
      job={presentation ?? {}}
      failureSummary={failureSummary}
      compact={compact}
      onAction={onAction}
    />
  );
  const hasActions = Boolean(
    failureSummary ||
    presentation?.issues?.error ||
    presentation?.issues?.failed_files ||
    presentation?.issues?.governance_reviews ||
    presentation?.scan,
  );
  const pipeline = presentation?.scan ? (
    <JobScanSummary
      headline={presentation.scan}
      scan={compact ? undefined : presentation.scanDetails}
      pending={query.isPending}
    />
  ) : (
    <JobPipeline job={job} details={pipelineDetails} compact={compact} pending={query.isPending} />
  );
  const detailError =
    query.isError && !pipelineDetails && job.stages.length > 0 ? (
      <div className="text-status-error flex items-center gap-2 text-xs">
        <span>단계 정보를 불러오지 못했습니다.</span>
        <Button type="button" size="xs" variant="ghost" onClick={() => void query.refetch()}>
          다시 시도
        </Button>
      </div>
    ) : null;

  if (compact)
    return (
      <TableRow>
        <TableCell className="min-w-48 max-w-80 whitespace-normal py-4">
          <div className="space-y-1">
            {title}
            <div className="flex items-center gap-2">
              {identity}
              {hasActions ? actions : null}
            </div>
          </div>
        </TableCell>
        <TableCell>
          <StatusBadge tone={view.tone}>{view.label}</StatusBadge>
        </TableCell>
        <TableCell className="min-w-40">
          <JobProgress percent={progress} status={job.status} compact />
        </TableCell>
        <TableCell>
          {pipeline}
          {detailError}
        </TableCell>
        <TableCell>{updated}</TableCell>
        <TableCell className="text-right">{menu}</TableCell>
      </TableRow>
    );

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
            {menu}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1">
          <span className="text-xs font-medium">전체 진행률</span>
          <div className="min-w-40 flex-1">
            <JobProgress percent={progress} status={job.status} />
          </div>
          <span className="text-muted-foreground text-xs tabular-nums">
            대상 {job.file_count.toLocaleString()}건
          </span>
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

function JobProgress({
  percent,
  status,
  compact = false,
}: {
  percent?: number;
  status: JobRow["status"];
  compact?: boolean;
}) {
  if (percent === undefined) return <span className="text-muted-foreground text-xs">준비 중</span>;
  const progress = Math.max(0, Math.min(100, percent));
  return (
    <div className={cn("flex items-center", compact ? "gap-3" : "gap-5")}>
      <span
        className={cn(
          "shrink-0 font-semibold tabular-nums",
          compact ? "w-10 text-sm" : "w-12 text-xl tracking-tight",
        )}
      >
        {percent}%
      </span>
      <div
        role="progressbar"
        aria-label="전체 진행률"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={progress}
        className="bg-muted relative h-2 min-w-16 flex-1 overflow-hidden rounded-full"
      >
        {status === "RUNNING" && progress < 100 ? (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 right-0 overflow-hidden motion-reduce:hidden"
            style={{ left: `${progress}%` }}
          >
            <span className="bg-linear-to-r via-status-running/25 absolute inset-y-0 left-0 w-1/3 animate-[ardp-scan-sweep_3s_ease-in-out_infinite] from-transparent to-transparent" />
          </span>
        ) : null}
        <div
          className={cn(
            "relative h-full overflow-hidden rounded-full transition-[width] duration-500 motion-reduce:transition-none",
            ACCENT[status],
          )}
          style={{ width: `${progress}%` }}
        >
          {status === "RUNNING" && progress > 0 && progress < 100 ? (
            <span
              aria-hidden="true"
              className="bg-linear-to-r pointer-events-none absolute inset-y-0 left-0 w-1/3 animate-[ardp-scan-sweep_2.4s_ease-in-out_infinite] from-transparent via-white/40 to-transparent motion-reduce:hidden"
            />
          ) : null}
        </div>
      </div>
    </div>
  );
}
