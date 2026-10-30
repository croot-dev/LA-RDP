import type { JobHold, JobStageSummary, JobState } from "@/lib/api/jobs";

/** 목록은 `held`, 상세는 `holds` 를 제공한다. 두 표현을 같은 판단으로 모은다. */
export type JobSnapshot = {
  status: JobState;
  held?: boolean | null;
  holds?: readonly Pick<JobHold, "stage_id">[] | null;
};

export function isJobHeld(job: JobSnapshot): boolean {
  return job.holds != null ? job.holds.length > 0 : Boolean(job.held);
}

/** 목록의 held만으로 전체 보류라고 추정하지 않는다. */
export function isWholeJobHeld(job: JobSnapshot): boolean {
  return Boolean(job.holds?.some((hold) => hold.stage_id === null));
}

export function canStartJob(job: JobSnapshot): boolean {
  return job.status === "DRAFT";
}

/** 최초 실행과 보류 해제를 구분한다. STANDBY는 계속 진행으로 실행한다. */
export function getJobStartAction(job: JobSnapshot): "start" | "release" | null {
  if (canStartJob(job)) return "start";
  return canReleaseJob(job) ? "release" : null;
}

export function canDeleteJob(job: JobSnapshot): boolean {
  return job.status !== "STANDBY" && (job.status !== "RUNNING" || isWholeJobHeld(job));
}

export function canHoldJob(job: JobSnapshot): boolean {
  return job.status === "RUNNING" && !isWholeJobHeld(job) && (job.holds != null || !job.held);
}

export function canReleaseJob(job: JobSnapshot): boolean {
  return (job.status === "RUNNING" || job.status === "STANDBY") && isJobHeld(job);
}

export function canRerunJob(job: JobSnapshot): boolean {
  return job.status === "DONE" || job.status === "FAILED" || job.status === "CANCELED";
}

/** 진행 중에도 일부 단계가 대기 중이면 계속 진행을 제공한다. */
export function canContinueJob(
  job: JobSnapshot,
  stages?: readonly Pick<JobStageSummary, "status">[],
): boolean {
  return (
    job.status === "STANDBY" ||
    (job.status === "RUNNING" && Boolean(stages?.some((stage) => stage.status === "STANDBY")))
  );
}

/** 보류는 이미 처리 중인 run을 멈추지 않으므로 완료 상태를 계속 조회한다. */
export function shouldPollJob(job: JobSnapshot): boolean {
  return job.status === "RUNNING";
}
