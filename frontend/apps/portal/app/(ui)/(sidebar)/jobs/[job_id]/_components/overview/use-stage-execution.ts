"use client";

import { useRef, useState } from "react";
import { useToast } from "@/components/ardp/toast-provider";
import { useConfirm } from "@/hooks/use-confirm";
import { messageOf } from "@/hooks/use-form-submit";
import type { JobOverview, JobPipelineStage } from "@/lib/api/jobs";
import { isWholeJobHeld } from "@/lib/job-policy";
import { getJobStageExecution, type JobStageAction } from "@/lib/job-stage-policy";
import { useJobExecutionAction, type JobExecutionAction } from "@/lib/queries/jobs";
import { STAGE_LABEL } from "../../../_components/job-ui";

function stageRequest(action: JobStageAction, stageId: string): JobExecutionAction {
  switch (action) {
    case "start-job":
      return { action: "start" };
    case "start":
    case "retry":
      return { action: "retry-stage", stageId };
    case "rerun":
      return { action: "rerun-stage", stageId };
    default:
      return { action, stageId };
  }
}

/** 단계 실행도 Job 단위 요청 잠금과 캐시 갱신을 공유한다. */
export function useStageExecution(job: JobOverview, stages: JobPipelineStage[]) {
  const mutation = useJobExecutionAction(job.job_id);
  const confirm = useConfirm();
  const { toast } = useToast();
  const acting = useRef(false);
  const [working, setWorking] = useState(false);

  async function execute(stageId: string, action: JobStageAction) {
    if (acting.current || mutation.isPending) return;
    const index = stages.findIndex((stage) => stage.id === stageId);
    const stage = stages[index];
    if (!stage) return;
    const execution = getJobStageExecution(job, stage, stages[index - 1], stages.slice(index + 1));
    if (!execution || execution.action !== action || execution.disabledReason) return;
    const label = STAGE_LABEL[stageId] ?? stageId;
    acting.current = true;
    setWorking(true);
    try {
      if (
        action === "rerun" &&
        !(await confirm({
          title: `${label} 재시작`,
          description: `${label} 단계의 기존 산출물을 다시 생성합니다. 이후 단계의 결과는 자동으로 갱신되지 않습니다.`,
          confirmLabel: "재시작",
        }))
      )
        return;
      const count = await mutation.mutateAsync(stageRequest(action, stageId));
      if (count === 0) {
        toast({
          type: "info",
          title: `${label} 단계에 실행할 항목이 없습니다.`,
          description: "앞 단계 처리 상태와 대기 항목을 확인해 주세요.",
        });
        return;
      }
      const held = isWholeJobHeld(job) || stage.held;
      toast({
        type: "success",
        title: `${label} ${execution.label} 요청을 완료했습니다.`,
        description:
          action === "hold"
            ? "이미 처리 중인 항목은 완료될 수 있습니다."
            : action !== "release" && held
              ? "보류 중인 항목은 보류 해제 후 실행됩니다."
              : typeof count === "number"
                ? `처리 대상 ${count.toLocaleString()}건`
                : undefined,
      });
    } catch (cause) {
      toast({
        type: "error",
        title: `${label} ${execution.label}에 실패했습니다.`,
        description: messageOf(cause),
      });
    } finally {
      acting.current = false;
      setWorking(false);
    }
  }

  return { execute, busy: working || mutation.isPending };
}
