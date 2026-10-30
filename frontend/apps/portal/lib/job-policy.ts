import type { JobState } from "@/lib/api/jobs";

/** 목록은 `held`, 상세는 `holds` 를 제공한다. 두 표현을 같은 판단으로 모은다. */
export type JobSnapshot = {
  status: JobState;
  held?: boolean | null;
  holds?: readonly unknown[] | null;
};

export function isJobHeld(job: JobSnapshot): boolean {
  return job.held ?? Boolean(job.holds?.length);
}

export function canStartJob(job: JobSnapshot): boolean {
  return job.status === "DRAFT" || job.status === "STANDBY" || canReleaseJob(job);
}

/** 실행은 최초 시작·검토 후 실행과 중지된 작업의 재개를 같은 메뉴로 제공한다. */
export function getJobStartAction(job: JobSnapshot): "start" | "release" | null {
  if (!canStartJob(job)) return null;
  return canReleaseJob(job) ? "release" : "start";
}

export function canDeleteJob(job: JobSnapshot): boolean {
  return job.status !== "RUNNING" || isJobHeld(job);
}

export function canHoldJob(job: JobSnapshot): boolean {
  return job.status === "RUNNING" && !isJobHeld(job);
}

export function canReleaseJob(job: JobSnapshot): boolean {
  return job.status === "RUNNING" && isJobHeld(job);
}

export function canRerunJob(job: JobSnapshot): boolean {
  return job.status !== "DRAFT";
}

/** 보류 중인 Job 은 `RUNNING` 상태여도 자동 조회하지 않는다. */
export function shouldPollJob(job: JobSnapshot): boolean {
  return job.status === "RUNNING" && !isJobHeld(job);
}
