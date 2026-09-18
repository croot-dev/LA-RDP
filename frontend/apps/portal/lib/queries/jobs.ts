import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  createJob,
  deleteJob,
  getJobConnections,
  getJobDetails,
  getStageOutputs,
  getStagePipeline,
  listJobs,
  startJob,
  type JobFilter,
  type JobRow,
  type JobState,
} from "@/lib/api/jobs";

/**
 * Job 목록의 캐시 키. 키를 아는 유일한 자리.
 *
 * @remarks
 * 화면이 키를 직접 사용하면 무효화 지점이 분산되고, 누락 시 목록 미갱신으로만 노출.
 */
const JOBS = "jobs";

/** 목록 폴링 주기. */
export const JOBS_POLL_MS = 10_000;

/**
 * 펼친 행의 상세 폴링 주기.
 *
 * @remarks
 * 목록보다 짧다 — 펼친 행은 지금 보고 있는 대상이고, 한 번에 펼치는 행이 한둘이라
 * 목록 전체를 그 주기로 부르는 것보다 부담이 작다.
 */
export const JOB_DETAILS_POLL_MS = 5_000;

/** 등록 후 목록에 실행 대기 중인 Job을 반영한다. 실행은 별도 요청이다. */
export function useCreateJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: createJob,
    retry: false,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: [JOBS] });
    },
  });
}

/** 시작 요청 완료 후 Job 목록과 상세 캐시 갱신. */
export function useStartJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: startJob,
    retry: false,
    onSettled: () => client.invalidateQueries({ queryKey: [JOBS] }),
  });
}

/** 삭제 완료 후 Job 목록과 상세 캐시 갱신. */
export function useDeleteJob() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: deleteJob,
    retry: false,
    onSettled: () => client.invalidateQueries({ queryKey: [JOBS] }),
  });
}

/** 아직 끝나지 않은 Job 인가. 다시 받을지 가른다. */
export function isJobLive(state: JobState): boolean {
  return state === "RUNNING";
}

export function jobsQueryOptions(filter: JobFilter) {
  return queryOptions({
    queryKey: [JOBS, filter],
    queryFn: () => listJobs(filter),
    // 쪽을 넘기는 동안 옛 목록을 그대로 둔다. 매번 비우면 표가 깜빡이고,
    // 그 사이 높이가 무너져 스크롤 위치가 튄다.
    placeholderData: (previous) => previous,
    // 도는 Job 이 없으면 값이 변할 일이 없어 폴링을 멈춘다.
    refetchInterval: (query) =>
      query.state.data?.items.some((job) => isJobLive(job.status)) ? JOBS_POLL_MS : false,
  });
}

/**
 * 펼친 행 하나의 상세.
 *
 * @remarks
 * `enabled` 로 펼친 행만 조회한다 — 접으면 요청이 멈추고 캐시는 남아 다시 펼칠 때
 * 즉시 그려진다. 폴링은 아직 도는 Job 에만 건다.
 */
export function jobDetailsQueryOptions(
  jobId: JobRow["job_id"],
  options: { enabled: boolean; live: boolean },
) {
  return queryOptions({
    queryKey: [JOBS, "details", jobId],
    queryFn: () => getJobDetails(jobId),
    enabled: options.enabled,
    refetchInterval: options.live ? JOB_DETAILS_POLL_MS : false,
  });
}

/** 수집 단계의 원천별 결과. 등록 시 고른 Connection 과 그 수집 건수. */
export function jobConnectionsQueryOptions(jobId: JobRow["job_id"]) {
  return queryOptions({
    queryKey: [JOBS, "connections", jobId],
    queryFn: () => getJobConnections(jobId),
  });
}

/** 고른 STEP 하나가 다룬 파일 목록. */
export function stageOutputsQueryOptions(
  jobId: JobRow["job_id"],
  stageId: string,
  query: { q?: string; status?: string; page: number; size: number },
) {
  return queryOptions({
    queryKey: [JOBS, "outputs", jobId, stageId, query],
    queryFn: () => getStageOutputs(jobId, stageId, query),
    // 쪽을 넘기는 동안 옛 목록을 그대로 둔다. 매번 비우면 칸 높이가 무너진다.
    placeholderData: (previous) => previous,
  });
}

/** 고른 STEP 하나의 진행. 단계가 도는 동안은 값이 바뀌므로 상세와 같은 주기로 받는다. */
export function stagePipelineQueryOptions(
  jobId: JobRow["job_id"],
  stageId: string,
  options: { live: boolean } = { live: false },
) {
  return queryOptions({
    queryKey: [JOBS, "pipeline", jobId, stageId],
    queryFn: () => getStagePipeline(jobId, stageId),
    refetchInterval: options.live ? JOB_DETAILS_POLL_MS : false,
  });
}
