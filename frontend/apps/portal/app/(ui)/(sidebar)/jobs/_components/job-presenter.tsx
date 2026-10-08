"use client";

import { useQuery } from "@tanstack/react-query";
import { Clock3, LoaderCircle, MoreVertical, Play } from "lucide-react";
import Link from "next/link";
import { useRef, useState, type ReactNode } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import { useSince } from "@/hooks/use-since";
import type { JobRow } from "@/lib/api/jobs";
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
  type JobAction,
  type JobPresentation,
  type StageBadgeView,
} from "./job-ui";

/**
 * 상태별 배경색 토큰. 진행 막대와 카드 좌측 액센트가 공유.
 *
 * @remarks
 * 면 전용 `-solid` 를 쓴다. 글자용 원색은 채도가 낮아 막대로 칠하면 회색으로 읽힌다.
 */
export const ACCENT: Record<JobRow["status"], string> = {
  DRAFT: "bg-status-waiting-solid",
  RUNNING: "bg-status-running-solid",
  DONE: "bg-status-success-solid",
  FAILED: "bg-status-error-solid",
  CANCELED: "bg-status-waiting-solid",
};

/** {@link useJobPresenter} 의 인자. */
export interface JobPresenterOptions {
  job: JobRow;
  presentation?: JobPresentation;
  /** 목록형 여부. 파이프라인·조치 영역의 밀도를 결정 */
  compact: boolean;
  onAction: (action: JobAction) => void;
}

/**
 * 목록형과 확장형이 공유하는 조회·조작과 표시 조각.
 *
 * @remarks
 * 두 보기는 같은 Job 을 같은 캐시로 읽고 같은 조작을 제공한다. 다른 것은 배치뿐이라
 * 조회·변이·파생값을 여기 모으고 각 보기는 반환된 조각을 배치만 한다. 두 보기가 각자
 * 조회하면 같은 Job 에 대해 폴링이 두 벌이 된다.
 *
 * @param options - 대상 Job 과 보기 밀도
 * @returns 각 보기가 배치할 표시 조각과 상태값
 */
export function useJobPresenter({ job, presentation, compact, onAction }: JobPresenterOptions) {
  const view: StageBadgeView = STATE_VIEW[job.status];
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
      toast({ type: "error", title: "Job 시작에 실패했습니다.", description: messageOf(cause) });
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
  // 목록형은 단계 popover 가 열린 동안만 상세 조회. 그 외엔 목록 응답의 단계 요약으로 표시
  const [inspecting, setInspecting] = useState(false);
  const query = useQuery({
    ...jobDetailsQueryOptions(job.job_id, {
      enabled: (!compact || inspecting) && job.stages.length > 0,
      live,
    }),
    refetchInterval: live ? JOBS_POLL_MS : false,
    staleTime: JOBS_POLL_MS,
  });
  const details = query.data;
  const since = useSince(job.progress?.at, live);
  const failureSummary = stageFailureSummary(job.stages, details);

  const title = (
    <Link href={`/jobs/${job.job_id}`} className="hover:text-primary break-words font-semibold">
      {job.title}
    </Link>
  );
  const identity = <span className="text-muted-foreground text-xs">#{job.job_id}</span>;
  const updated = (
    <span className="text-muted-foreground flex items-center gap-1.5 whitespace-nowrap text-xs">
      <Clock3 className="size-3.5" aria-hidden="true" />
      {since ? since : "업데이트 정보 없음"}
    </span>
  );
  const runButton =
    job.status === "DRAFT" ? (
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        className="text-primary"
        aria-label={`${job.title} 실행`}
        title={start.isPending ? "시작 중…" : "실행"}
        disabled={start.isPending || remove.isPending}
        aria-busy={start.isPending}
        onClick={() => void runStart()}
      >
        {start.isPending ? <LoaderCircle className="animate-spin" /> : <Play />}
      </Button>
    ) : null;
  const menu =
    jobMenu(job.status).length > 0 ? (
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
                item === "delete" && "text-status-error",
              )}
              disabled={item === "delete" && (remove.isPending || start.isPending)}
              onClick={() => {
                if (item === "delete") return void runDelete();
              }}
            >
              {item === "delete" && remove.isPending ? "삭제 중…" : MENU_LABEL[item]}
            </Button>
          ))}
        </PopoverContent>
      </Popover>
    ) : null;
  const actions = (
    <JobCardActions
      job={presentation ?? {}}
      failureSummary={failureSummary ?? (job.status === "FAILED" ? "Job 처리 실패" : null)}
      compact={compact}
      onAction={onAction}
    />
  );
  const hasActions = Boolean(
    job.status === "FAILED" ||
    failureSummary ||
    presentation?.issues?.error ||
    presentation?.issues?.failed_files ||
    presentation?.scan,
  );
  const pipeline = presentation?.scan ? (
    <JobScanSummary
      headline={presentation.scan}
      scan={compact ? undefined : presentation.scanDetails}
      pending={query.isLoading}
    />
  ) : (
    <JobPipeline
      job={job}
      details={details}
      compact={compact}
      pending={query.isLoading}
      onInspect={setInspecting}
    />
  );
  // 상세가 아직 없고 단계가 있는 Job 만 오류로 본다. 단계가 없으면 조회 자체를 하지 않는다.
  const detailError: ReactNode =
    query.isError && !details && job.stages.length > 0 ? (
      <div className="text-status-error flex items-center gap-2 text-xs">
        <span>단계 정보를 불러오지 못했습니다.</span>
        <Button type="button" size="xs" variant="ghost" onClick={() => void query.refetch()}>
          다시 시도
        </Button>
      </div>
    ) : null;

  return {
    view,
    details,
    focus: focusDetail(presentation?.currentStage, details),
    progress: job.progress?.percent,
    title,
    identity,
    updated,
    runButton,
    menu,
    actions,
    hasActions,
    pipeline,
    detailError,
  };
}

/** {@link JobProgress} 의 props. */
export interface JobProgressProps {
  /** 미지정 시 `준비 중` 표기 */
  percent?: number;
  status: JobRow["status"];
  compact?: boolean;
}

/**
 * 전체 진행률 표기. 수치와 막대로 구성.
 *
 * @remarks
 * `RUNNING` 인 동안에만 훑고 지나가는 표시를 얹는다. 멈춘 Job 에 움직임을 주면 아직
 * 도는 것으로 읽힌다.
 */
export function JobProgress({ percent, status, compact = false }: JobProgressProps) {
  if (percent === undefined) return <span className="text-muted-foreground text-xs">준비 중</span>;
  const progress = Math.max(0, Math.min(100, percent));
  return (
    <div className={cn("flex items-center", compact ? "gap-3" : "gap-5")}>
      <span
        className={cn(
          "shrink-0 font-normal tabular-nums",
          compact ? "w-10 text-sm" : "w-12 text-lg tracking-tight",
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
        className="bg-muted relative h-2 min-w-16 flex-1 overflow-hidden rounded-sm"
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
            "relative h-full overflow-hidden rounded-sm transition-[width] duration-500 motion-reduce:transition-none",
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
