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
  return job.status === "DRAFT";
}

export function canDeleteJob(job: JobSnapshot): boolean {
  return job.status !== "RUNNING";
}

export function canHoldJob(job: JobSnapshot): boolean {
  return job.status === "RUNNING" && !isJobHeld(job);
}

export function canReleaseJob(job: JobSnapshot): boolean {
  return isJobHeld(job);
}

export function canRerunJob(job: JobSnapshot): boolean {
  return job.status === "DONE" || job.status === "FAILED" || job.status === "CANCELED";
}

/** 보류 중인 Job 은 `RUNNING` 상태여도 자동 조회하지 않는다. */
export function shouldPollJob(job: JobSnapshot): boolean {
  return job.status === "RUNNING" && !isJobHeld(job);
}
