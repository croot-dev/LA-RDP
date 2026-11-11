import type { paths } from "@ardp/api-client";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * 대시보드가 쓰는 Data Handler 의 집계 조회. 게이트웨이가 `/api/v1/jobs/definitions/*` 로 중계.
 *
 * @remarks
 * 수치의 재료는 전부 Data Handler 의 run 기록. 다른 컴포넌트에 직접 묻지 않으므로 컴포넌트
 * 하나가 내려가 있어도 조회는 성공.
 *
 * @packageDocumentation
 */

type Ok<Path extends keyof paths> = paths[Path] extends {
  get: { responses: { 200: { content: { "application/json": infer Body } } } };
}
  ? Body
  : never;

/** 컴포넌트별 KPI. 카드 한 장이 컨테이너 하나. */
export type ComponentKpis = Ok<"/api/v1/jobs/definitions/kpis/components">;
export type ComponentKpiCard = ComponentKpis["components"][number];
export type ComponentKpiValue = ComponentKpiCard["kpis"][number];

/** 일별 Job 처리 건수 · 재시도율 · 정책 판. */
export type JobKpis = Ok<"/api/v1/jobs/definitions/kpis/jobs">;

/** 단계별 큐. 병목 판단의 재료. */
export type Queues = Ok<"/api/v1/jobs/definitions/queues">;
export type QueueRow = Queues["queues"][number];

export async function getComponentKpis(signal?: AbortSignal): Promise<ComponentKpis> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/kpis/components", {
    signal,
  });
  if (error || !data) throw new Error(`컴포넌트 KPI 조회 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 최근 `days` 일의 처리 추이.
 *
 * @param days - 오늘을 포함한 일수
 * @param tz - 날짜를 끊는 시간대(IANA 이름). 보는 사람의 하루 기준
 */
export async function getJobKpis(days: number, tz: string, signal?: AbortSignal): Promise<JobKpis> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/kpis/jobs", {
    params: { query: { days, tz } },
    signal,
  });
  if (error || !data) throw new Error(`처리 추이 조회 실패: ${detailOf(error)}`);
  return data;
}

export async function getQueues(signal?: AbortSignal): Promise<Queues> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/queues", { signal });
  if (error || !data) throw new Error(`큐 조회 실패: ${detailOf(error)}`);
  return data;
}
