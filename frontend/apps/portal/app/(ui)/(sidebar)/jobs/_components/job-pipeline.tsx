"use client";

import { ArrowRight, CircleAlert, Files } from "lucide-react";
import Link from "next/link";
import { Fragment } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import type { JobPipelineDetails, JobRow, StageStatus } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

import { connectorKind, stageBadge, STAGE_LABEL } from "./job-ui";
import { PipelineLine, PipelineStageIcon, PIPELINE_TONE as TONE } from "./pipeline-visual";

/**
 * 파이프라인 단계 띠. 단계 원과 그 사이의 대기 Queue 로 구성.
 *
 * @remarks
 * 같은 단계 데이터를 `compact` 로 두 밀도로 그린다 — 확장형은 단계별 진행률과 완료
 * 수치까지, 목록형은 아이콘만. 두 컴포넌트로 나누면 단계 표시 규칙이 두 벌이 된다.
 *
 * @param details - 상세 조회 결과. 미지정 시 목록 summary 의 상태만으로 표시
 * @param pending - 상세 조회 중 여부. 진행률 자리에 skeleton 배치
 * @param onInspect - 단계 popover 열림·닫힘 통지
 */
export function JobPipeline({
  stages,
  status: jobStatus,
  held,
  fileCount,
  details,
  compact = false,
  pending = false,
  onInspect,
}: {
  stages: JobRow["stages"];
  status: JobRow["status"];
  held: JobRow["held"];
  fileCount: JobRow["file_count"];
  details?: JobPipelineDetails;
  compact?: boolean;
  pending?: boolean;
  onInspect?: (open: boolean) => void;
}) {
  if (stages.length === 0)
    return <p className="text-muted-foreground text-xs">파이프라인 준비 중</p>;
  return (
    <ol
      className={cn("flex items-center", compact ? "w-max py-2" : "w-full overflow-x-auto py-2")}
      aria-label="파이프라인 단계"
    >
      {stages.map((stage, index) => {
        const detail = details?.stages.find((item) => item.id === stage.id);
        const status = detail?.status ?? stage.status;
        const badge = stageBadge(stage, jobStatus, detail, held);
        const label = STAGE_LABEL[stage.id] ?? stage.id;
        const count = detail?.counts;
        const failed = count?.failed ?? stage.failed ?? 0;
        const description = `${label}: ${badge.label}${detail ? `, 진행률 ${detail.percent}%` : ""}${count?.total != null ? `, 완료 ${count.completed.toLocaleString()} / ${count.total.toLocaleString()}` : ""}${failed > 0 ? `, 실패 ${failed.toLocaleString()}건` : ""}`;
        const previous = stages[index - 1];
        const previousStatus = previous
          ? (details?.stages.find((item) => item.id === previous.id)?.status ?? previous.status)
          : undefined;
        return (
          <Fragment key={stage.id}>
            {!compact && stage.id === "ingest" ? (
              <li
                aria-label={`전체 파일 ${fileCount.toLocaleString()}개`}
                className="bg-muted/30 flex shrink-0 items-center gap-2 rounded-lg border px-3 py-2"
              >
                <Files aria-hidden="true" className="text-muted-foreground size-4" />
                <div className="whitespace-nowrap">
                  {/* <p className="text-muted-foreground text-[11px]">전체 파일</p> */}
                  <p className="text-sm font-semibold tabular-nums">{fileCount.toLocaleString()}</p>
                </div>
              </li>
            ) : null}
            {previousStatus || (!compact && stage.id === "ingest") ? (
              <PipelineConnector
                previousStatus={previousStatus}
                count={count?.requested ?? null}
                compact={compact}
                label={label}
                running={jobStatus === "RUNNING" && !held && status === "RUNNING"}
              />
            ) : null}
            <li className={compact ? "shrink-0" : "min-w-max flex-1"}>
              <Popover onOpenChange={onInspect}>
                <PopoverTrigger asChild>
                  <button
                    type="button"
                    aria-label={description}
                    className={cn(
                      "focus-visible:ring-ring flex w-full cursor-pointer rounded-lg text-left outline-none focus-visible:ring-2",
                      compact
                        ? "items-center justify-center"
                        : "hover:bg-muted/50 items-center justify-center gap-2 px-1 py-1",
                    )}
                  >
                    <PipelineStageIcon
                      status={status}
                      tone={badge.tone}
                      compact={compact}
                      failed={failed}
                      suspended={held && status === "RUNNING"}
                    />
                    {!compact ? (
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex items-baseline gap-2 whitespace-nowrap">
                          <span className="text-xs font-medium">{label}</span>
                          {detail ? (
                            <p
                              className={cn(
                                "text-base tabular-nums leading-6",
                                status === "FAILED" && "text-status-error",
                              )}
                            >
                              {detail.percent}%
                            </p>
                          ) : pending ? (
                            <Skeleton className="h-6 w-10" />
                          ) : null}
                        </div>
                        <div className="flex items-center gap-1.5">
                          {held && status === "RUNNING" ? (
                            <p className="text-muted-foreground text-[11px]">중지</p>
                          ) : count?.total != null ? (
                            <p className="text-muted-foreground whitespace-nowrap text-[11px] tabular-nums">
                              {count.completed.toLocaleString()} / {count.total.toLocaleString()}
                            </p>
                          ) : (
                            <p className="text-muted-foreground text-[11px]">{badge.label}</p>
                          )}
                          {failed > 0 ? (
                            <Badge
                              variant="outline"
                              aria-label={`${label} 실패 ${failed.toLocaleString()}건`}
                              className="border-status-error-border bg-status-error-subtle text-status-error gap-1 px-1 py-0 text-[10px] leading-4"
                            >
                              <CircleAlert className="size-3" />
                              실패 {failed.toLocaleString()}
                            </Badge>
                          ) : null}
                        </div>
                      </div>
                    ) : null}
                  </button>
                </PopoverTrigger>
                <PopoverContent
                  aria-label={`${label} 진행 상세`}
                  className="space-y-3"
                  side="top"
                  sideOffset={8}
                >
                  <div className="flex items-center justify-between gap-3">
                    <h3 className="text-sm font-semibold">{label}</h3>
                    <Badge variant="secondary" className={TONE[badge.tone]}>
                      {badge.label}
                    </Badge>
                  </div>
                  {detail ? (
                    <div className="flex items-center justify-between text-sm">
                      <span className="text-muted-foreground">진행률</span>
                      <span className="font-semibold tabular-nums">{detail.percent}%</span>
                    </div>
                  ) : null}
                  {count ? (
                    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                      {(
                        [
                          ["전체", count.total],
                          ["등록", count.registered],
                          ["대기", count.requested],
                          ["처리 중", count.running],
                          ["완료", count.completed],
                          ["실패", count.failed],
                          ["중단", count.aborted],
                        ] as const
                      ).map(([name, value]) => (
                        <div key={name} className="flex items-center justify-between gap-2">
                          <dt className="text-muted-foreground">{name}</dt>
                          <dd
                            className={cn(
                              "tabular-nums",
                              name === "실패" && failed > 0 && "text-status-error",
                            )}
                          >
                            {value == null ? "집계 전" : `${value.toLocaleString()}건`}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  ) : (
                    <div className="text-muted-foreground space-y-2 text-xs" role="status">
                      <p>
                        {pending
                          ? "진행 상세 정보를 불러오는 중입니다."
                          : "진행 상세 정보를 불러오지 못했습니다."}
                      </p>
                      {failed > 0 ? (
                        <p className="text-status-error">실패 {failed.toLocaleString()}건</p>
                      ) : null}
                    </div>
                  )}
                </PopoverContent>
              </Popover>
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
  running,
}: {
  previousStatus?: StageStatus;
  count: number | null;
  compact: boolean;
  label: string;
  running: boolean;
}) {
  // 수집 앞의 진입 Queue에는 이전 STEP이 없다.
  const entry = !previousStatus;
  const kind = connectorKind(previousStatus ?? "DRAFT", count);
  const showCount = (!compact && count !== null && count > 0) || entry;
  const queueDescription =
    count === null
      ? `${label} 대기 Queue 집계 전`
      : `${label} 대기 Queue ${count.toLocaleString()}건`;
  return (
    <li
      className={cn(
        "relative flex shrink-0 items-center justify-center",
        compact ? "h-7 min-w-6" : "h-8 min-w-8",
        !compact && "max-w-16 flex-1",
        showCount && "min-w-max",
      )}
    >
      <PipelineLine kind={kind} compact={compact}>
        {!compact && running && kind === "queued" && count !== null && count > 0 ? (
          <span className="ardp-pipe-flow text-status-running block size-full motion-reduce:hidden" />
        ) : null}
      </PipelineLine>
      {showCount ? (
        <span
          title={queueDescription}
          aria-label={queueDescription}
          className="bg-card text-muted-foreground relative mx-1 whitespace-nowrap rounded-full border px-1.5 py-0.5 text-[10px] tabular-nums leading-3"
        >
          {count?.toLocaleString() ?? "—"}
        </span>
      ) : null}
    </li>
  );
}
