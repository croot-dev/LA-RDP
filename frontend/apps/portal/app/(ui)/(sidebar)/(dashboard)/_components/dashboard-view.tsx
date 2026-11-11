"use client";

import { useQuery } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";
import { candidatesQueryOptions } from "@/lib/queries/candidates";
import {
  componentKpisQueryOptions,
  jobKpisQueryOptions,
  queuesQueryOptions,
} from "@/lib/queries/dashboard";
import { jobDetailsQueryOptions, jobsQueryOptions } from "@/lib/queries/jobs";

import { useOpenedAt } from "../_lib/use-opened-at";
import {
  toActionItems,
  toComponentKpis,
  toOpsMetrics,
  toPipeline,
  toSummary,
  toThroughput,
} from "../_lib/view-model";
import { ActionItems } from "./action-items";
import { ComponentKpi } from "./component-kpi";
import { PipelineOverview } from "./pipeline-overview";
import { SummaryStrip } from "./summary-strip";
import { ThroughputChart } from "./throughput-chart";

/** 사용자 검토 항목과 최근 Job 을 찾는 범위. 목록 한 페이지. */
const RECENT_JOBS = { page: 1, size: 20 } as const;

/** 처리 추이 차트의 일수. 오늘 포함. */
const THROUGHPUT_DAYS = 7;

/** 건수만 필요한 조회. 행은 한 건만 요청. */
const PENDING_CANDIDATES = { status: "CANDIDATE", page: 1, size: 1 } as const;

const EMPTY_COUNTS = { total: 0, draft: 0, running: 0, standby: 0, done: 0, failed: 0 };

/**
 * 대시보드 화면 구성.
 *
 * @remarks
 * 기준 시각과 차트 날짜 축이 브라우저 시각 기준이라 클라이언트 컴포넌트. 시각이 정해지기 전
 * 첫 렌더에는 기준 시각 미표시, 처리 추이는 조회 보류.
 *
 * 조회는 영역마다 독립. 하나가 실패해도 나머지 영역은 표시.
 */
export function DashboardView() {
  const openedAt = useOpenedAt();
  // 서버 렌더에서는 브라우저 시간대를 알 수 없음. 마운트 뒤에만 결정.
  const timeZone = openedAt ? Intl.DateTimeFormat().resolvedOptions().timeZone : null;

  const jobs = useQuery(jobsQueryOptions(RECENT_JOBS));
  const latest = jobs.data?.items[0];
  const details = useQuery(
    jobDetailsQueryOptions(latest?.job_id ?? 0, {
      enabled: latest !== undefined,
      live: latest?.status === "RUNNING",
    }),
  );
  const queues = useQuery(queuesQueryOptions());
  const componentKpis = useQuery(componentKpisQueryOptions());
  const jobKpis = useQuery(jobKpisQueryOptions(THROUGHPUT_DAYS, timeZone));
  const candidates = useQuery(candidatesQueryOptions(PENDING_CANDIDATES));

  const pendingCandidates = candidates.data
    ? Number(candidates.data.counts.CANDIDATE ?? candidates.data.total)
    : null;

  return (
    <>
      <div className="-mt-4 flex min-h-6 items-center justify-end gap-2">
        {openedAt ? (
          <>
            <Badge variant="secondary">오늘</Badge>
            <span className="text-muted-foreground text-sm">
              {openedAt.format("MM월 DD일 HH:mm")} 기준
            </span>
          </>
        ) : null}
      </div>

      <SummaryStrip
        summary={toSummary(
          jobs.data?.counts ?? EMPTY_COUNTS,
          queues.data,
          jobKpis.data?.retry_rate,
        )}
      />

      <ComponentKpi
        items={componentKpis.isPending ? [] : toComponentKpis(componentKpis.data ?? null)}
      />

      <section aria-label="작업 운영 현황" className="grid gap-5 xl:grid-cols-12">
        <ThroughputChart
          days={toThroughput(jobKpis.data)}
          metrics={toOpsMetrics(componentKpis.data)}
          className="xl:col-span-8"
        />
        <PipelineOverview pipeline={toPipeline(latest, details.data)} className="xl:col-span-4" />
      </section>

      <section aria-label="운영 세부 현황" className="grid gap-5 xl:grid-cols-12">
        <ActionItems
          items={toActionItems(jobs.data?.items ?? [], pendingCandidates)}
          className="xl:col-span-12"
        />
      </section>
    </>
  );
}
