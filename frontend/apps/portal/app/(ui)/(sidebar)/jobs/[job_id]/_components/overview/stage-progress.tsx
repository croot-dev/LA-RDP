"use client";

import { Play, RotateCw, Square } from "lucide-react";

import { DataTable } from "@/components/ardp/data-table";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { TableCell, TableHead } from "@/components/ui/table";
import type { JobPipelineStage, JobState } from "@/lib/api/jobs";
import { isWholeJobHeld, type JobSnapshot } from "@/lib/job-policy";
import { getJobStageExecution, type JobStageAction } from "@/lib/job-stage-policy";
import { cn } from "@/lib/utils";

import { jobBadge, STAGE_LABEL } from "../../../_components/job-ui";
import { panel } from "./panel";
import { StageProgressCounts } from "./stage-progress-counts";
import { StageProgressTime } from "./stage-progress-time";

const STAGE_ICONS: Record<JobStageAction, typeof Play> = {
  "start-job": Play,
  start: Play,
  hold: Square,
  release: Play,
  continue: Play,
  retry: RotateCw,
  rerun: RotateCw,
};

/** {@link StageProgress} 의 props. */
export interface StageProgressProps {
  stages: JobPipelineStage[];
  job: JobSnapshot;
  /** 상태의 표시 이름을 내는 함수. 미수행과 대기를 가르는 판단이 호출부에 있음 */
  stateLabel: (value: JobState) => string;
  onErrors: (stageId: string) => void;
  onExecute: (stageId: string, action: JobStageAction) => void;
  busy?: boolean;
}

/** 단계별 건수와 처리 시간 표. */
export function StageProgress({
  stages,
  job,
  stateLabel,
  onErrors,
  onExecute,
  busy = false,
}: StageProgressProps) {
  const rows = stages.map((stage, index) => {
    const held = isWholeJobHeld(job) || stage.held;
    const execution = getJobStageExecution(job, stage, stages[index - 1]);
    return {
      ...stage,
      held,
      badge: jobBadge({ status: stage.status, held }, stateLabel(stage.status)),
      order: String(index + 1).padStart(2, "0"),
      execution: execution ? { ...execution, Icon: STAGE_ICONS[execution.action] } : null,
    };
  });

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
            stage.status === "RUNNING" &&
              !stage.held &&
              "bg-status-running/5 hover:bg-status-running/10",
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
              <StatusBadge tone={stage.badge.tone}>{stage.badge.label}</StatusBadge>
            </TableCell>
            <TableCell className="whitespace-normal">
              <StageProgressCounts stage={stage} onErrors={onErrors} />
            </TableCell>
            <TableCell className="whitespace-normal">
              <StageProgressTime stage={stage} />
            </TableCell>
            <TableCell>
              {stage.execution && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  title={stage.execution.disabledReason ?? stage.execution.label}
                  aria-label={`${STAGE_LABEL[stage.id] ?? stage.id} ${stage.execution.label}`}
                  aria-description={stage.execution.disabledReason}
                  disabled={busy || Boolean(stage.execution.disabledReason)}
                  onClick={() => {
                    if (!busy && stage.execution && !stage.execution.disabledReason)
                      onExecute(stage.id, stage.execution.action);
                  }}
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
