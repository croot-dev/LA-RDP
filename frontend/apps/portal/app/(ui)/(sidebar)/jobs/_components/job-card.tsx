"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, MoreVertical } from "lucide-react";
import { useRef, useState, type ComponentProps } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import { useSince } from "@/hooks/use-since";
import type { JobRow } from "@/lib/api/jobs";
import { formatWhen } from "@/lib/format";
import { isJobLive, jobDetailsQueryOptions, useDeleteJob, useStartJob } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import { JobCardActions } from "./job-card-actions";
import { JobScanSummary } from "./job-scan-summary";
import { JobStageStrip } from "./job-stage-strip";
import {
  focusDetail,
  focusLabel,
  jobMenu,
  MENU_LABEL,
  STATE_VIEW,
  stageFailureSummary,
  type JobAction,
  type JobPresentation,
  type JobMenuItem,
} from "./job-view";

const ACCENT: Record<JobRow["status"], string> = {
  DRAFT: "bg-status-waiting",
  RUNNING: "bg-status-running",
  DONE: "bg-status-success",
  FAILED: "bg-status-error",
  CANCELED: "bg-status-waiting",
};

/** {@link JobCard} 의 props. */
export interface JobCardProps {
  job: JobRow;
  presentation?: JobPresentation;
  /** 처음부터 펼친 채로 그릴지. 기본값 접힘 */
  defaultOpen?: boolean;
  /** 케밥 메뉴 선택 시 호출 */
  onMenu: (item: JobMenuItem) => void;
  /** 하단 조치 버튼 선택 시 호출 */
  onAction: (action: JobAction) => void;
}

/**
 * Job 목록의 카드 한 건.
 *
 * @remarks
 * 접힘·펼침은 별도 컴포넌트가 아니라 표시 정보 범위의 차이이고, 행마다 따로 정한다.
 * 상세는 펼친 카드가 스스로 조회 — 목록 전체에 상세를 실으면 사람이 보지 않는 행의
 * 수치까지 만들게 된다.
 *
 * {@link JobCardActions} 만 예외로 양쪽 모두 노출 — 목록을 훑어 조치 대상을 고를 수
 * 있어야 하기 때문.
 */
export function JobCard({
  job,
  presentation,
  defaultOpen = false,
  onMenu,
  onAction,
}: JobCardProps) {
  const view = STATE_VIEW[job.status];
  const [open, setOpen] = useState(defaultOpen);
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
  const query = useQuery(jobDetailsQueryOptions(job.job_id, { enabled: open, live }));
  /** 마지막 보고 이후 경과 시간. 진행 중에는 초마다 갱신. */
  const since = useSince(job.progress?.at, live);
  /**
   * 지금 그릴 상세.
   *
   * @remarks
   * `enabled: false` 는 새 요청만 막고 받아 둔 데이터는 캐시에 남긴다. 그대로 쓰면
   * 접어도 상세가 계속 그려져 카드가 펼친 채로 굳는다. 다시 펼칠 때 즉시 그리려면
   * 캐시는 남겨 두어야 하므로, 지우는 대신 접힌 동안만 안 보게 한다.
   */
  const pipelineDetails = open ? query.data : undefined;
  const detailsPending = open && query.isPending;
  // 병목·중단 지점은 상세 수치가 근거이므로 펼친 카드에만 노출.
  const focus = focusDetail(presentation?.currentStage, pipelineDetails);
  // 스캔 중 Job 은 진행률도 단계도 아직 없다. 그 자리를 스캔 현황이 대신한다.
  const hasSummary =
    Boolean(job.progress) || Boolean(focus) || Boolean(presentation?.scan) || job.stages.length > 0;

  /**
   * 요약 아래에 덧붙는 영역.
   *
   * @remarks
   * 조회 실패만 남는다. 불러오는 중은 별도 절을 만들지 않고 채워질 자리에서 직접
   * 알린다 — 오지 않을 블록을 예고하면 도착한 뒤 화면이 어긋난다.
   */
  const detailError =
    open && !pipelineDetails && query.isError ? (
      <ExpandedSection className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-status-error text-sm">상세 정보를 불러오지 못했습니다.</p>
        <Button type="button" variant="outline" onClick={() => void query.refetch()}>
          다시 시도
        </Button>
      </ExpandedSection>
    ) : null;

  return (
    <Card className={cn("relative overflow-hidden py-0", live && "ardp-job-running")}>
      <span
        aria-hidden="true"
        className={cn("absolute inset-y-0 left-0 w-1", ACCENT[job.status])}
      />

      <CardContent className="space-y-3 px-4 py-3 pl-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-semibold">{job.title}</h3>
              <StatusBadge tone={view.tone}>{view.label}</StatusBadge>
            </div>
            <p className="text-muted-foreground mt-0.5 text-xs">
              {job.created_at ? formatWhen(job.created_at, { seconds: true }) : "생성 시각 미기록"}
            </p>
          </div>

          <div className="flex shrink-0 items-center gap-1">
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-expanded={open}
              aria-label={`${job.title} ${open ? "간단히 보기" : "상세히 보기"}`}
              onClick={() => setOpen((current) => !current)}
            >
              <ChevronDown className={cn("transition-transform", open && "rotate-180")} />
            </Button>

            <Popover>
              <PopoverTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`${job.title} 메뉴`}
                >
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
                      (item === "start" && start.isPending) ||
                      (item === "delete" && remove.isPending)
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
          </div>
        </div>

        {hasSummary || detailError ? (
          <div className="bg-muted/40 divide-y rounded-lg border">
            {hasSummary ? (
              <div className="space-y-2 p-3">
                {job.progress || focus ? (
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    {job.progress ? (
                      <p className="flex flex-wrap items-baseline gap-2 text-sm">
                        <span className="text-muted-foreground">진행률</span>
                        <span
                          className={cn(
                            "text-xl font-semibold",
                            job.status === "FAILED" ? "text-status-error" : "text-foreground",
                          )}
                        >
                          {job.progress.percent}%
                        </span>
                      </p>
                    ) : null}

                    {focus ? (
                      <p
                        className={cn(
                          "ml-auto flex items-center gap-2 rounded-md px-2 py-1 text-xs",
                          job.status === "FAILED" ? "bg-status-error-subtle" : "bg-secondary",
                        )}
                      >
                        <span className="text-muted-foreground">{focusLabel(job.status)}</span>
                        <span className="font-semibold">{focus}</span>
                      </p>
                    ) : null}

                    {/* 진행률과 같은 행의 오른쪽 끝. focus 가 있으면 그 뒤에 붙는다. */}
                    {since ? (
                      <span className={cn("text-muted-foreground text-xs", !focus && "ml-auto")}>
                        {since} 업데이트 됨
                      </span>
                    ) : null}
                  </div>
                ) : null}

                {/* 스캔 중에는 단계가 아직 정해지지 않아 띠에 그릴 칸이 없다. */}
                {presentation?.scan ? (
                  <JobScanSummary
                    headline={presentation?.scan}
                    scan={open ? presentation?.scanDetails : undefined}
                    pending={detailsPending}
                  />
                ) : (
                  <JobStageStrip
                    job={job}
                    currentStage={presentation?.currentStage}
                    pipelineDetails={pipelineDetails}
                    pending={detailsPending}
                  />
                )}
              </div>
            ) : null}

            {detailError}
          </div>
        ) : null}

        <JobCardActions
          job={presentation ?? {}}
          failureSummary={stageFailureSummary(job.stages, pipelineDetails)}
          onAction={onAction}
        />
      </CardContent>
    </Card>
  );
}

/**
 * 요약 영역 아래로 펼쳐지는 하위 영역.
 *
 * @remarks
 * 자체 테두리 미보유. 상세 도착 시 박스가 하나 더 생기는 것이 아니라 기존 박스가
 * 확장된 것으로 보이게 하기 위함이며, 구분선은 부모의 `divide-y` 담당.
 */
function ExpandedSection({ className, children, ...rest }: ComponentProps<"div">) {
  return (
    <div
      className={cn("animate-in fade-in slide-in-from-top-1 p-3 duration-300", className)}
      {...rest}
    >
      {children}
    </div>
  );
}
