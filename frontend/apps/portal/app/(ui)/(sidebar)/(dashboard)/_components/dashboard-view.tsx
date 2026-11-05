"use client";

import { Badge } from "@/components/ui/badge";

import {
  ACTION_ITEMS,
  COMPONENT_KPIS,
  GOVERNANCE,
  OPS_METRICS,
  PIPELINE,
  SUMMARY,
  sampleThroughput,
} from "../_lib/sample";
import { useOpenedAt } from "../_lib/use-opened-at";
import { ActionItems } from "./action-items";
import { ComponentKpi } from "./component-kpi";
import { GovernanceOverview } from "./governance-overview";
import { PipelineOverview } from "./pipeline-overview";
import { SummaryStrip } from "./summary-strip";
import { ThroughputChart } from "./throughput-chart";

/**
 * 대시보드 화면 구성.
 *
 * @remarks
 * 기준 시각과 차트 날짜 축이 브라우저 시각 기준이라 클라이언트 컴포넌트. 시각이 정해지기 전
 * 첫 렌더에는 기준 시각 미표시, 차트는 빈 상태.
 */
export function DashboardView() {
  const openedAt = useOpenedAt();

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

      <SummaryStrip summary={SUMMARY} />

      <ComponentKpi items={COMPONENT_KPIS} />

      <section aria-label="Pipeline 운영 현황" className="grid gap-5 xl:grid-cols-12">
        <ThroughputChart
          days={openedAt ? sampleThroughput(openedAt) : []}
          metrics={OPS_METRICS}
          className="xl:col-span-8"
        />
        <PipelineOverview pipeline={PIPELINE} className="xl:col-span-4" />
      </section>

      <section aria-label="운영 세부 현황" className="grid gap-5 xl:grid-cols-12">
        <GovernanceOverview governance={GOVERNANCE} className="xl:col-span-4" />
        <ActionItems items={ACTION_ITEMS} className="xl:col-span-8" />
      </section>
    </>
  );
}
