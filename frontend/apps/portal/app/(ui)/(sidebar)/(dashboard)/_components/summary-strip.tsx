import { Activity, CircleCheck, TriangleAlert, Workflow } from "lucide-react";

import { Card } from "@/components/ui/card";

import { formatCount } from "../_lib/format";
import type { PipelineBottleneck } from "./pipeline-overview";

/** 상단 요약 수치. 비율은 0~100. */
export interface DashboardSummary {
  runningJobs: number;
  totalJobs: number;
  failedJobs: number;
  failureRate: number;
  completionRate: number;
  /** 실패 뒤 다시 시도된 run 의 비율. run 이 없거나 조회 전이면 `null` */
  retryRate: number | null;
  /** 대기 중인 단계가 없으면 `null` */
  bottleneck: PipelineBottleneck | null;
}

/**
 * 실행 중 · 실패 · 완료율 · 현재 병목의 4칸 요약.
 *
 * @remarks
 * 칸 사이 구분선은 `gap-px` 사이로 비치는 카드 배경. 2열·4열 전환 시 테두리 조합을 따로 둘 필요 없음.
 */
export function SummaryStrip({ summary }: { summary: DashboardSummary }) {
  const cells = [
    {
      label: "실행 중",
      value: `${formatCount(summary.runningJobs)}건`,
      detail: `전체 Job ${formatCount(summary.totalJobs)}건`,
      icon: Workflow,
    },
    {
      label: "실패",
      value: `${formatCount(summary.failedJobs)}건`,
      detail: `실패율 ${summary.failureRate.toFixed(1)}%`,
      icon: TriangleAlert,
    },
    {
      label: "완료율",
      value: `${summary.completionRate.toFixed(1)}%`,
      detail: `재시도율 ${summary.retryRate === null ? "—" : `${summary.retryRate.toFixed(1)}%`}`,
      icon: CircleCheck,
    },
    {
      label: "현재 병목",
      value: summary.bottleneck?.stage ?? "-",
      detail: summary.bottleneck
        ? `${formatCount(summary.bottleneck.waiting)}건 대기`
        : "대기 없음",
      icon: Activity,
    },
  ];

  return (
    <Card
      aria-label="운영 요약"
      className="bg-border gap-px overflow-hidden py-0 sm:grid sm:grid-cols-2 xl:grid-cols-4"
    >
      {cells.map(({ label, value, detail, icon: Icon }) => (
        <div key={label} className="bg-card flex items-start justify-between gap-4 p-5">
          <div className="min-w-0">
            <p className="text-muted-foreground text-sm">{label}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums tracking-tight">{value}</p>
            <p className="text-muted-foreground mt-1 text-xs">{detail}</p>
          </div>
          <span className="bg-muted text-muted-foreground rounded-lg border p-2">
            <Icon className="size-4" aria-hidden="true" />
          </span>
        </div>
      ))}
    </Card>
  );
}
