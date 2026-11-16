"use client";

import { Fragment } from "react";

import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type { JobOutputStage, StageStatus } from "@/lib/api/jobs";
import { formatDuration, formatWhen } from "@/lib/format";

import { STAGE_LABEL } from "../../../_components/job-ui";
import { PipelineLine, PipelineStageIcon } from "../../../_components/pipeline-visual";
import { isRunClosed, statusLabel, statusTone } from "./pipeline-data";

const RUN_STAGE_STATUS: Record<string, StageStatus> = {
  REGISTERED: "DRAFT",
  REQUESTED: "DRAFT",
  RUNNING: "RUNNING",
  COMPLETED: "DONE",
  FAILED: "FAILED",
  ABORTED: "CANCELED",
};

/**
 * 단계의 종료 시각 표기.
 *
 * @remarks
 * 끝나지 않은 run 의 `finished_at` 은 조회 시각이므로 종료로 미표기.
 */
function finishedLabel(stage: JobOutputStage): string {
  if (!stage.started_at) return "-";
  if (stage.status && !isRunClosed(stage.status)) return "진행 중";
  return formatWhen(stage.finished_at, { fallback: "-" });
}

/** 응답에 포함된 단계만 표시 상태를 연결한다. 다른 단계의 결과를 추정하지 않는다. */
export function OutputPipeline({
  stages,
  held,
  onError,
}: {
  stages: JobOutputStage[];
  held: boolean;
  onError: (stage: JobOutputStage) => void;
}) {
  return (
    <TooltipProvider>
      <ol className="flex w-max items-center pb-4" aria-label="산출물 단계별 상태">
        {Object.entries(STAGE_LABEL).map(([id, label], index) => {
          const stage = stages.find((item) => item.id === id);
          const status = stage?.status;
          const state = status ? RUN_STAGE_STATUS[status] : undefined;
          const suspended = held && status === "RUNNING";
          const time =
            stage?.elapsed_seconds == null ? null : formatDuration(stage.elapsed_seconds);
          const description = `${label}: ${suspended ? "중지" : status ? statusLabel(status) : "미도달"}${time ? ` · ${time}` : ""}`;
          return (
            <Fragment key={id}>
              {index > 0 && (
                <li aria-hidden="true" className="relative flex h-7 w-8 shrink-0 items-center">
                  <PipelineLine kind="unknown" />
                </li>
              )}
              <li className="relative shrink-0">
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      aria-label={status === "FAILED" ? `${description} · 오류 보기` : description}
                      aria-haspopup={status === "FAILED" ? "dialog" : undefined}
                      onClick={status === "FAILED" && stage ? () => onError(stage) : undefined}
                      className="focus-visible:ring-ring rounded-full outline-none focus-visible:ring-2"
                    >
                      <PipelineStageIcon
                        status={state}
                        tone={suspended ? "waiting" : status ? statusTone(status) : "waiting"}
                        suspended={suspended}
                      />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent side="top" className="max-w-none">
                    <p className="font-medium">
                      {`${label} ${suspended ? "중지" : status ? statusLabel(status) : "처리 전"}`}
                    </p>
                    {stage?.run_id && (
                      <>
                        <p className="mt-1 opacity-70">{stage.run_id}</p>
                        <dl className="mt-1 grid grid-cols-[auto_max-content] gap-x-2 tabular-nums">
                          <dt>시작</dt>
                          <dd>{formatWhen(stage.started_at, { fallback: "-" })}</dd>
                          <dt>종료</dt>
                          <dd>{finishedLabel(stage)}</dd>
                        </dl>
                      </>
                    )}
                  </TooltipContent>
                </Tooltip>
                {time && (
                  <span
                    aria-hidden="true"
                    className="text-muted-foreground absolute left-1/2 top-full mt-0.5 -translate-x-1/2 whitespace-nowrap text-[10px] tabular-nums"
                  >
                    {time}
                  </span>
                )}
              </li>
            </Fragment>
          );
        })}
      </ol>
    </TooltipProvider>
  );
}
