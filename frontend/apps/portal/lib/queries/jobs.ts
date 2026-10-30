import { queryOptions, useIsMutating, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  continueJob,
  createJob,
  deleteJob,
  getJobConnections,
  getJobDetails,
  getJobErrors,
  getJobOutputs,
  getJobOverview,
  getStageOutputs,
  holdJob,
  type JobOutputsQuery,
  type JobErrorsQuery,
  listJobs,
  releaseJob,
  rerunJob,
  rerunJobStage,
  retryJobStage,
  startJob,
  toJobErrorsQuery,
  type JobFilter,
  type JobRow,
} from "@/lib/api/jobs";
import { shouldPollJob } from "@/lib/job-policy";

/**
 * Job 목록의 캐시 키. 키를 아는 유일한 자리.
 *
 * @remarks
 * 화면이 키를 직접 사용하면 무효화 지점이 분산되고, 누락 시 목록 미갱신으로만 노출.
 */
const JOBS = "jobs";

/** 오류 뷰어가 열린 동안만 사용한다. 페이지 이동에는 이전 결과를 유지하고 조건 변경에는 비운다. */
export function jobErrorsQueryOptions(
  jobId: number,
  filter: JobErrorsQuery,
  options: { live?: boolean } = {},
) {
  const query = toJobErrorsQuery(filter);
  return queryOptions({
    queryKey: [JOBS, "errors", jobId, query],
    queryFn: ({ signal }) => getJobErrors(jobId, query, signal),
    staleTime: JOB_DETAILS_POLL_MS,
    refetchInterval: options.live ? JOB_DETAILS_POLL_MS : false,
    retry: false,
    placeholderData: (previous, previousQuery) => {
      const previousFilter = previousQuery?.queryKey[3] as JobErrorsQuery | undefined;
      return previousQuery?.queryKey[2] === jobId &&
        previousFilter?.stage_id === query.stage_id &&
        previousFilter?.file_name === query.file_name &&
        previousFilter?.run_id === query.run_id
        ? previous
        : undefined;
    },
  });
}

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

export type JobExecutionAction =
  | { action: "start" | "rerun" | "delete" }
  | { action: "hold"; stageId?: string }
  | { action: "release"; stageId: string }
  | { action: "continue"; stageId?: string }
  | { action: "retry-stage" | "rerun-stage"; stageId: string };

async function executeJobAction(jobId: number, request: JobExecutionAction) {
  switch (request.action) {
    case "start":
      return startJob(jobId);
    case "hold":
      return holdJob(jobId, request.stageId);
    case "release":
      return releaseJob(jobId, request.stageId);
    case "continue":
      return continueJob(jobId, request.stageId);
    case "rerun":
      return rerunJob(jobId);
    case "retry-stage": {
      const result = await retryJobStage(jobId, request.stageId);
      return result.opened + result.reopened;
    }
    case "rerun-stage":
      return (await rerunJobStage(jobId, request.stageId)).reopened;
    case "delete":
      return deleteJob(jobId);
  }
}

/** 실행·보류·계속 진행 후 목록과 상세의 상태를 다시 읽는다. */
export function useJobExecutionAction(jobId: number) {
  const client = useQueryClient();
  const mutationKey = [JOBS, "execution", jobId];
  const pending = useIsMutating({ mutationKey }) > 0;
  const mutation = useMutation({
    mutationKey,
    mutationFn: (request: JobExecutionAction) => executeJobAction(jobId, request),
    retry: false,
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: [JOBS] }),
        client.invalidateQueries({ queryKey: ["job-overview", String(jobId)] }),
      ]),
  });
  return {
    ...mutation,
    isPending: pending,
    // 같은 Job의 목록 실행 버튼과 팝오버가 렌더 갱신 전에도 중복 요청하지 않게 한다.
    mutateAsync: (...args: Parameters<typeof mutation.mutateAsync>) => {
      if (client.isMutating({ mutationKey })) {
        return Promise.reject(new Error("작업 처리 중입니다. 완료 후 다시 시도해 주세요."));
      }
      return mutation.mutateAsync(...args);
    },
  };
}

export function jobOverviewQueryOptions(jobId: number, enabled = true) {
  return queryOptions({
    queryKey: ["job-overview", String(jobId)],
    queryFn: () => getJobOverview(String(jobId)),
    enabled,
    retry: false,
  });
}

export function jobsQueryOptions(filter: JobFilter) {
  return queryOptions({
    queryKey: [JOBS, filter],
    queryFn: () => listJobs(filter),
    // 쪽을 넘기는 동안 옛 목록을 그대로 둔다. 매번 비우면 표가 깜빡이고,
    // 그 사이 높이가 무너져 스크롤 위치가 튄다.
    placeholderData: (previous) => previous,
    // 보류 여부와 관계없이 실행 중인 run의 완료 상태를 반영한다.
    refetchInterval: (query) =>
      query.state.data?.items.some(shouldPollJob) ? JOBS_POLL_MS : false,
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
    staleTime: 60_000,
  });
}

/** Job 전체의 파일별 단계 진행 목록. */
export function jobOutputsQueryOptions(jobId: JobRow["job_id"], query: JobOutputsQuery) {
  return queryOptions({
    queryKey: [JOBS, "outputs", jobId, query],
    queryFn: () => getJobOutputs(jobId, query),
    // 쪽을 넘기는 동안 옛 목록을 그대로 둔다. 매번 비우면 칸 높이가 무너진다.
    placeholderData: (previous) => previous,
  });
}

/** 파일 이름이 비어 있는 복수 원본 단계도 Run ID로 정확하게 찾는다. */
export function jobRunErrorQueryOptions(
  jobId: number,
  stageId: string,
  runId: string,
  live = false,
) {
  return queryOptions({
    queryKey: [JOBS, "run-error", jobId, stageId, runId],
    queryFn: async ({ signal }) => {
      const result = await getJobErrors(
        jobId,
        { stage_id: stageId, run_id: runId, page: 1, size: 1 },
        signal,
      );
      return result.items.find((item) => item.run_id === runId) ?? null;
    },
    staleTime: JOB_DETAILS_POLL_MS,
    refetchInterval: live ? JOB_DETAILS_POLL_MS : false,
    retry: false,
  });
}
