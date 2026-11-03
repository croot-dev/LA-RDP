"use client";

import { Fragment } from "react";

import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type { JobOutputStage, StageStatus } from "@/lib/api/jobs";

import { STAGE_LABEL } from "../../../_components/job-ui";
import { PipelineLine, PipelineStageIcon } from "../../../_components/pipeline-visual";
import { statusLabel, statusTone } from "./pipeline-data";

const RUN_STAGE_STATUS: Record<string, StageStatus> = {
  REGISTERED: "DRAFT",
  REQUESTED: "DRAFT",
  RUNNING: "RUNNING",
  COMPLETED: "DONE",
  FAILED: "FAILED",
  ABORTED: "CANCELED",
};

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
      <ol className="flex w-max items-center" aria-label="산출물 단계별 상태">
        {Object.entries(STAGE_LABEL).map(([id, label], index) => {
          const stage = stages.find((item) => item.id === id);
          const status = stage?.status;
          const state = status ? RUN_STAGE_STATUS[status] : undefined;
          const suspended = held && status === "RUNNING";
          const description = `${label}: ${suspended ? "중지" : status ? statusLabel(status) : "미도달"}${stage?.elapsed_seconds != null ? ` · ${stage.elapsed_seconds}초` : ""}`;
          return (
            <Fragment key={id}>
              {index > 0 && (
                <li aria-hidden="true" className="relative flex h-7 w-6 shrink-0 items-center">
                  <PipelineLine kind="unknown" />
                </li>
              )}
              <li className="shrink-0">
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
                    {`${label} ${suspended ? "중지" : status ? statusLabel(status) : "처리 전"}`}
                    <br />
                    {stage?.run_id}
                  </TooltipContent>
                </Tooltip>
              </li>
            </Fragment>
          );
        })}
      </ol>
    </TooltipProvider>
  );
}
