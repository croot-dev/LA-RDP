"use client";

import { Play, RotateCw, Square } from "lucide-react";

import { DataTable } from "@/components/ardp/data-table";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { TableCell, TableHead } from "@/components/ui/table";
import type { JobPipelineStage, JobState } from "@/lib/api/jobs";
import { formatDuration, formatWhen } from "@/lib/format";
import { cn } from "@/lib/utils";

import { STATE_VIEW, STAGE_LABEL } from "../../../_components/job-ui";
import { format, panel } from "./panel";

/** 대상·완료 줄과 대기·처리 중·실패 줄 사이 간격. */
const countGroup = "flex flex-col gap-y-1.5";
/** 항목 사이 간격. 셀 너비와 무관하게 내용 너비로 묶고, 부족하면 항목 단위로 줄을 바꾼다. */
const countRow = "flex flex-wrap items-baseline gap-x-4 gap-y-1";
/** 항목 안의 이름·숫자 간격. */
const countItem = "inline-flex items-baseline gap-x-1.5 whitespace-nowrap";

/** 단계 상태에 따라 실행 열에 표시할 동작. 취소 상태에는 동작을 표시하지 않는다. */
const STAGE_EXECUTION: Record<JobState, { label: string; Icon: typeof Play } | null> = {
  DRAFT: { label: "시작", Icon: Play },
  RUNNING: { label: "중지", Icon: Square },
  DONE: { label: "재시작", Icon: RotateCw },
  FAILED: { label: "재시작", Icon: RotateCw },
  STANDBY: null,
  CANCELED: null,
};

/** {@link StageProgress} 의 props. */
export interface StageProgressProps {
  stages: JobPipelineStage[];
  held?: boolean;
  /** 상태의 표시 이름을 내는 함수. 미수행과 대기를 가르는 판단이 호출부에 있음 */
  stateLabel: (value: JobState) => string;
  onErrors: (stageId: string) => void;
}

/**
 * 단계의 종료 시각 표기.
 *
 * @remarks
 * 열린 run(등록·요청·처리 중)이 있으면 `finished_at` 이 조회 시각이므로 종료로 미표기.
 */
function stageFinished(stage: JobPipelineStage): string {
  const { registered, requested, running } = stage.counts;
  if (registered + requested + running > 0) return "진행 중";
  return formatWhen(stage.finished_at, { fallback: "-" });
}

/** 단계별 건수와 처리 시간 표. */
export function StageProgress({ stages, held = false, stateLabel, onErrors }: StageProgressProps) {
  const rows = stages.map((stage, index) => ({
    ...stage,
    order: String(index + 1).padStart(2, "0"),
    startedLabel: formatWhen(stage.started_at, { fallback: "-" }),
    finishedLabel: stageFinished(stage),
    execution: STAGE_EXECUTION[stage.status],
  }));

  return (
    <section className={panel} aria-label="단계별 처리 현황">
      <h2 className="mb-3 text-sm font-semibold">단계별 처리 현황</h2>
      <DataTable
        rows={rows}
        empty="처리 단계 없음"
        rowKey={(stage) => stage.id}
        columnCount={5}
        className="min-w-0 [&_table]:min-w-[640px] [&_table]:table-fixed [&_table]:text-xs [&_table]:tabular-nums"
        rowProps={(stage) => ({
          className: cn(
            stage.status === "RUNNING" && !held && "bg-status-running/5 hover:bg-status-running/10",
            stage.status === "FAILED" && "bg-status-error/5 hover:bg-status-error/10",
          ),
        })}
        head={
          <>
            <TableHead scope="col" className="w-[15%] pl-4">
              단계
            </TableHead>
            <TableHead scope="col" className="w-[12%]">
              상태
            </TableHead>
            <TableHead scope="col" className="w-[28%]">
              처리 내역
            </TableHead>
            <TableHead scope="col" className="w-[40%]">
              시간 정보
            </TableHead>
            <TableHead scope="col" className="w-[5%]">
              실행
            </TableHead>
          </>
        }
        renderRow={(stage) => (
          <>
            <TableHead scope="row" className="pl-4 font-medium">
              <span className="text-muted-foreground mr-3 text-[10px]">{stage.order}</span>
              {STAGE_LABEL[stage.id] ?? stage.id}
            </TableHead>
            <TableCell>
              <StatusBadge
                tone={
                  held && stage.status === "RUNNING"
                    ? "waiting"
                    : (STATE_VIEW[stage.status]?.tone ?? "waiting")
                }
              >
                {held && stage.status === "RUNNING" ? "중지" : stateLabel(stage.status)}
              </StatusBadge>
            </TableCell>
            <TableCell className="whitespace-normal">
              <div className={countGroup}>
                <dl className={countRow}>
                  {(
                    [
                      ["대상", stage.counts.total],
                      ["완료", stage.counts.completed],
                    ] as const
                  ).map(([label, count]) => (
                    <div key={label} className={countItem}>
                      <dt>{label}</dt>
                      <dd className="text-base font-semibold">
                        {stage.counts.total === null || count === null ? "-" : format(count)}
                      </dd>
                    </div>
                  ))}
                </dl>
                <dl className={countRow}>
                  {(
                    [
                      ["waiting", "대기", stage.counts.registered + stage.counts.requested],
                      ["running", "처리 중", stage.counts.running],
                      ["failed", "실패", stage.counts.failed],
                    ] as const
                  ).map(([key, label, count]) => (
                    <div
                      key={key}
                      className={cn(
                        countItem,
                        (stage.counts.total === null || count === 0) && "text-muted-foreground",
                        stage.counts.total !== null &&
                          key === "failed" &&
                          count > 0 &&
                          "text-status-error font-semibold",
                        stage.counts.total !== null &&
                          key === "running" &&
                          count > 0 &&
                          "text-status-running font-semibold",
                      )}
                    >
                      {stage.counts.total !== null && key === "failed" && count > 0 ? (
                        <>
                          <dt className="sr-only">{label}</dt>
                          <dd>
                            <Button
                              type="button"
                              variant="link"
                              size="xs"
                              className={cn(
                                countItem,
                                "text-status-error h-auto p-0 font-semibold tabular-nums",
                              )}
                              aria-label={`${STAGE_LABEL[stage.id] ?? stage.id} 오류 내역 ${count}건 보기`}
                              aria-haspopup="dialog"
                              onClick={() => onErrors(stage.id)}
                            >
                              <span>{label}</span>
                              <span>{format(count)}</span>
                            </Button>
                          </dd>
                        </>
                      ) : (
                        <>
                          <dt className="whitespace-nowrap">{label}</dt>
                          <dd>{stage.counts.total === null ? "-" : format(count)}</dd>
                        </>
                      )}
                    </div>
                  ))}
                </dl>
              </div>
            </TableCell>
            <TableCell className="whitespace-normal">
              <div className="flex items-center gap-x-4">
                <div className="w-30 shrink-0 text-base font-semibold">
                  <span className="sr-only">경과 시간 </span>
                  {stage.elapsed_seconds == null ? "-" : formatDuration(stage.elapsed_seconds)}
                </div>
                <dl className="text-muted-foreground grid grid-cols-[auto_max-content] items-baseline gap-x-1.5 gap-y-1 whitespace-nowrap">
                  <dt className="font-medium">시작</dt>
                  <dd>{stage.startedLabel}</dd>
                  <dt className="font-medium">종료</dt>
                  <dd>{stage.finishedLabel}</dd>
                </dl>
              </div>
            </TableCell>
            <TableCell>
              {stage.execution && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  title={stage.execution.label}
                  aria-label={`${STAGE_LABEL[stage.id] ?? stage.id} ${stage.execution.label}`}
                >
                  <stage.execution.Icon className="size-4" aria-hidden="true" />
                </Button>
              )}
            </TableCell>
          </>
        )}
      />
    </section>
  );
}
