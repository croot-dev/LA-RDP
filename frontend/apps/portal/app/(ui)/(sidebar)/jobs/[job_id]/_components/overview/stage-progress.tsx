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

/**
 * Job 당 run 하나가 앞 단계의 문서 전부를 받는 단계.
 *
 * @remarks
 * 서버 `counts` 는 run 수라 앞 단계의 파일 수와 단위가 상이. 표시만 파일 수로 환산.
 * 묶음 run 생성 후 앞 단계 실패 건을 재시도해 성공하면 실제로 묶인 수보다 크게 표시.
 */
const BUNDLE_STAGES = new Set(["relation", "package"]);

/**
 * 묶음 단계 run 의 상태를 앞 단계 완료 건수에 옮긴 표시용 `counts`.
 *
 * @param counts - 서버가 준 run 수. `package` 는 봉인·발행 두 run 의 합
 * @param files - 앞 단계의 완료 건수
 * @returns 끝나지 않은 run 의 상태 하나에 `files` 를 모은 값. 전부 완료일 때만 완료
 */
function toFileCounts(
  counts: JobPipelineStage["counts"],
  files: number,
): JobPipelineStage["counts"] {
  if (counts.total === null) return counts;
  const state =
    (["failed", "aborted", "running", "standby", "requested", "registered"] as const).find(
      (key) => counts[key] > 0,
    ) ?? (counts.completed >= counts.total ? "completed" : "registered");
  return {
    total: files,
    registered: 0,
    requested: 0,
    standby: 0,
    running: 0,
    completed: 0,
    failed: 0,
    aborted: 0,
    [state]: files,
  };
}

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
  let files = 0;
  const rows = stages.map((stage, index) => {
    const held = isWholeJobHeld(job) || stage.held;
    const execution = getJobStageExecution(job, stage, stages[index - 1], stages.slice(index + 1));
    // 시간 셀과 실행 판단은 서버 `counts` 기준이라 처리 내역 셀에만 전달
    const counts =
      index > 0 && BUNDLE_STAGES.has(stage.id) ? toFileCounts(stage.counts, files) : stage.counts;
    files = counts.completed;
    return {
      ...stage,
      fileCounts: counts,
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
              총 소요 시간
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
              <StageProgressCounts
                stage={{ ...stage, counts: stage.fileCounts }}
                onErrors={onErrors}
              />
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
