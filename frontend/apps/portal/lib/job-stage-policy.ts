import type { JobPipelineStage } from "@/lib/api/jobs";
import { isWholeJobHeld, type JobSnapshot } from "@/lib/job-policy";

export type JobStageAction =
  "start-job" | "start" | "hold" | "release" | "continue" | "retry" | "rerun";
export type JobStageExecution = {
  action: JobStageAction;
  label: string;
  disabledReason?: string;
};

/** 실제 실행 조건을 기준으로 동작을 고른다. 선행 단계와 Job 전체 보류를 우회하지 않는다. */
export function getJobStageExecution(
  job: JobSnapshot,
  stage: JobPipelineStage,
  previous?: JobPipelineStage,
  following: readonly JobPipelineStage[] = [],
): JobStageExecution | null {
  if (job.status === "CANCELED" || stage.status === "CANCELED") return null;
  const active = job.status === "RUNNING" || job.status === "STANDBY";
  const wholeHeld = isWholeJobHeld(job);
  const stageHeld = job.holds?.some((hold) => hold.stage_id === stage.id) ?? stage.held;

  if (stage.counts.standby > 0 && active) return { action: "continue", label: "계속 진행" };
  if (
    active &&
    (stage.status === "RUNNING" || stage.status === "DRAFT") &&
    (stageHeld || wholeHeld)
  ) {
    return {
      action: "release",
      label: "재개",
      disabledReason: wholeHeld ? "Job 전체 보류를 먼저 해제해 주세요." : undefined,
    };
  }
  switch (stage.status) {
    case "RUNNING":
      return {
        action: "hold",
        label: "중지",
        disabledReason:
          job.status === "RUNNING" ? undefined : "실행 중인 작업에서만 중지할 수 있습니다.",
      };
    case "DONE":
      return {
        action: "rerun",
        label: "재시작",
        disabledReason: rerunDisabledReason(job, stage, previous, following),
      };
    case "FAILED":
      return {
        action: "retry",
        label: "재시작",
        disabledReason:
          job.status === "DRAFT"
            ? "작업을 먼저 시작해 주세요."
            : stage.counts.aborted > 0
              ? "취소된 항목은 새 작업으로 재실행해 주세요."
              : undefined,
      };
    case "DRAFT":
      if (job.status === "DRAFT")
        return {
          action: "start-job",
          label: "시작",
          disabledReason:
            stage.id === "ingest" ? undefined : "수집 단계부터 작업을 먼저 시작해 주세요.",
        };
      return {
        action: "start",
        label: "시작",
        disabledReason: previous?.counts.completed
          ? undefined
          : "앞 단계의 성공 결과를 기다리고 있습니다.",
      };
    default:
      return null;
  }
}

function rerunDisabledReason(
  job: JobSnapshot,
  stage: JobPipelineStage,
  previous: JobPipelineStage | undefined,
  following: readonly JobPipelineStage[],
): string | undefined {
  if (!["DONE", "FAILED", "STANDBY", "RUNNING"].includes(job.status))
    return "작업을 먼저 시작해 주세요.";
  if (job.status === "RUNNING") {
    if (following.some((next) => next.counts.running > 0))
      return "후속 단계의 처리가 끝난 뒤 재시작할 수 있습니다.";
    if (
      previous &&
      previous.counts.requested + previous.counts.running + previous.counts.standby > 0
    )
      return "앞 단계의 대기·처리가 끝난 뒤 재시작할 수 있습니다.";
    if (stage.standby && stage.standby_kind === "pass")
      return "패스 설정을 해제한 뒤 재시작해 주세요.";
  }
  if (stage.id !== "ingest" && !previous?.counts.completed)
    return "앞 단계의 성공 결과가 필요합니다.";
  return undefined;
}
