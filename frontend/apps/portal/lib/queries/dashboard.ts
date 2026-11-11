import { queryOptions } from "@tanstack/react-query";

import { getComponentKpis, getJobKpis, getQueues } from "@/lib/api/dashboard";

const DASHBOARD = "dashboard";

/** 대시보드 집계의 갱신 주기. 누적 수치라 Job 목록보다 느리게 본다. */
export const DASHBOARD_POLL_MS = 30_000;

export const componentKpisQueryOptions = () =>
  queryOptions({
    queryKey: [DASHBOARD, "component-kpis"],
    queryFn: ({ signal }) => getComponentKpis(signal),
    refetchInterval: DASHBOARD_POLL_MS,
  });

/**
 * 처리 추이.
 *
 * @param tz - 브라우저 시간대. 서버 렌더에서는 알 수 없어 `null` 이면 조회 보류
 */
export const jobKpisQueryOptions = (days: number, tz: string | null) =>
  queryOptions({
    queryKey: [DASHBOARD, "job-kpis", days, tz],
    queryFn: ({ signal }) => getJobKpis(days, tz ?? "UTC", signal),
    enabled: tz !== null,
    refetchInterval: DASHBOARD_POLL_MS,
  });

export const queuesQueryOptions = () =>
  queryOptions({
    queryKey: [DASHBOARD, "queues"],
    queryFn: ({ signal }) => getQueues(signal),
    refetchInterval: DASHBOARD_POLL_MS,
  });
