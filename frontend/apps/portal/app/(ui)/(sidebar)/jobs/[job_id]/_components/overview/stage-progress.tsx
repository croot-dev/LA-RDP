"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { TableCell, TableHead } from "@/components/ui/table";
import type { JobPipelineStage, JobState } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

import { STATE_VIEW, STAGE_LABEL } from "../../../_components/job-ui";
import { format, panel } from "./panel";

const ProcessingChart = dynamic(
  () => import("./processing-chart").then((module) => module.ProcessingChart),
  { ssr: false, loading: () => <div className="h-[215px] animate-pulse" /> },
);

/** 통계에서 비교할 축. */
type ChartMode = "volume" | "time";

/** {@link StageProgress} 의 props. */
export interface StageProgressProps {
  stages: JobPipelineStage[];
  scenario: JobState;
  held?: boolean;
  /** 상태의 표시 이름을 내는 함수. 미수행과 대기를 가르는 판단이 호출부에 있음 */
  stateLabel: (value: JobState) => string;
  onErrors: (stageId: string) => void;
}

/** 단계별 건수 표와 통계 차트. */
export function StageProgress({
  stages,
  scenario,
  held = false,
  stateLabel,
  onErrors,
}: StageProgressProps) {
  const [mode, setMode] = useState<ChartMode>("time");

  return (
    <section className={panel} aria-label="단계별 처리 현황">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-sm font-semibold">단계별 처리 현황</h2>
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <DataTable
          rows={stages}
          empty="처리 단계 없음"
          rowKey={(stage) => stage.id}
          columnCount={8}
          className="min-w-0 [&_table]:min-w-[480px] [&_table]:text-xs [&_table]:tabular-nums"
          rowProps={(stage) => ({
            className: cn(
              stage.status === "RUNNING" &&
                !held &&
                "bg-status-running/5 hover:bg-status-running/10",
              stage.status === "FAILED" && "bg-status-error/5 hover:bg-status-error/10",
            ),
          })}
          head={
            <>
              <TableHead scope="col">단계</TableHead>
              <TableHead scope="col">상태</TableHead>
              {["대상", "대기", "처리 중", "중단", "실패", "완료"].map((label) => (
                <TableHead key={label} scope="col" className="text-center">
                  {label}
                </TableHead>
              ))}
            </>
          }
          renderRow={(stage) => (
            <>
              <TableHead scope="row" className="font-medium">
                <span className="text-muted-foreground mr-3 text-[10px]">
                  0{stages.indexOf(stage) + 1}
                </span>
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
              <TableCell className="text-muted-foreground text-center">
                {stage.counts.total === null ? "—" : format(stage.counts.total)}
              </TableCell>
              {(
                [
                  ["waiting", stage.counts.registered + stage.counts.requested],
                  ["running", stage.counts.running],
                  ["aborted", stage.counts.aborted],
                  ["failed", stage.counts.failed],
                ] as const
              ).map(([key, count]) => (
                <TableCell
                  key={key}
                  className={cn(
                    "text-center",
                    count === 0 && "text-muted-foreground",
                    key === "failed" && count > 0 && "text-status-error font-semibold",
                    key === "running" && count > 0 && "text-status-running font-semibold",
                  )}
                >
                  {stage.counts.total === null ? (
                    "—"
                  ) : key === "failed" && count > 0 ? (
                    <Button
                      type="button"
                      variant="link"
                      size="xs"
                      className="text-status-error h-auto p-0 tabular-nums"
                      aria-label={`${STAGE_LABEL[stage.id] ?? stage.id} 오류 내역 ${count}건 보기`}
                      onClick={() => onErrors(stage.id)}
                    >
                      {format(count)}
                    </Button>
                  ) : (
                    format(count)
                  )}
                </TableCell>
              ))}
              <TableCell className="text-center font-semibold">
                {stage.counts.total === null ? "—" : format(stage.counts.completed)}
              </TableCell>
            </>
          )}
        />
        <div
          id="job-processing-statistics"
          className="min-w-0 border-t pt-3 2xl:border-l 2xl:border-t-0 2xl:pl-4 2xl:pt-0"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold">
              {mode === "volume" ? "단계별 처리량 분포" : "단계별 경과 시간 비교"}
            </h3>
            <div className="flex gap-1" role="group" aria-label="통계 종류">
              {(
                [
                  ["volume", "처리량"],
                  ["time", "소요 시간"],
                ] as const
              ).map(([value, label]) => (
                <Button
                  key={value}
                  size="xs"
                  variant={mode === value ? "secondary" : "ghost"}
                  aria-pressed={mode === value}
                  onClick={() => setMode(value)}
                >
                  {label}
                </Button>
              ))}
            </div>
          </div>
          {scenario === "DRAFT" ? (
            <div className="text-muted-foreground flex h-[215px] items-center justify-center text-sm">
              실행 전 · 통계 없음
            </div>
          ) : (
            <ProcessingChart stages={stages} mode={mode} />
          )}
        </div>
      </div>
    </section>
  );
}
