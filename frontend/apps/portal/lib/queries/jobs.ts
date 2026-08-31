import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  deactivateJob,
  getJobDetails,
  listJobs,
  type JobFilter,
  type JobPage,
  type JobState,
} from "@/lib/api/job-list";

/**
 * Job 목록의 캐시 키. **키를 아는 곳은 여기뿐이다.**
 *
 * @remarks
 * 화면이 키를 직접 쓰기 시작하면 무효화할 자리가 여러 곳이 되고, 한 곳을 빠뜨렸을 때
 * 「목록이 안 바뀐다」로만 보인다. 그래서 조회도 무효화도 이 파일을 거친다.
 */
const JOBS = "jobs";

/** 아직 끝나지 않은 Job 인가. 다시 받을지 가른다. */
export function isJobLive(state: JobState): boolean {
  return state === "running" || state === "scanning";
}

/**
 * 목록을 다시 받을 주기.
 *
 * @remarks
 * 도는 Job 이 한 건도 없으면 값이 변할 일이 없어 폴링하지 않는다.
 *
 * @returns 갱신이 필요 없으면 `false`
 */
export function jobRefreshInterval(page: JobPage | undefined): 10_000 | false {
  if (!page) return false;
  return page.items.some(({ state }) => isJobLive(state)) ? 10_000 : false;
}

export function jobsQueryOptions(filter: JobFilter) {
  return queryOptions({
    queryKey: [JOBS, filter],
    queryFn: () => listJobs(filter),
    // 쪽을 넘기는 동안 옛 목록을 그대로 둔다. 매번 비우면 표가 깜빡이고,
    // 그 사이 높이가 무너져 스크롤 위치가 튄다.
    placeholderData: (previous) => previous,
    // refetchInterval: (query) => jobRefreshInterval(query.state.data),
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
  jobId: string,
  options: { enabled: boolean; live: boolean },
) {
  return queryOptions({
    queryKey: [JOBS, "details", jobId],
    queryFn: () => getJobDetails(jobId),
    enabled: options.enabled,
    refetchInterval: options.live ? 10_000 : false,
  });
}

/**
 * Job 을 비활성으로.
 *
 * @remarks
 * 성공하면 목록을 무효화한다 — 화면이 「다시 받아라」를 세지 않는다.
 */
export function useDeactivateJob() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (jobId: string) => deactivateJob(jobId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [JOBS] }),
  });
}
