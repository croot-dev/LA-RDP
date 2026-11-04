"use client";

import type { EChartsOption } from "echarts";

import { EChart } from "@/components/ardp/echarts";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ECHARTS_THEME } from "@/lib/charts/theme";
import day from "@/lib/dayjs";

/** 하루치 Job 처리 건수. */
export interface ThroughputDay {
  /** `YYYY-MM-DD`. 축에는 `MM/DD` 로 표기 */
  date: string;
  done: number;
  failed: number;
}

/** 차트 하단 운영 지표 한 칸. 값은 단위까지 붙인 표기. */
export interface OpsMetric {
  label: string;
  value: string;
}

/** {@link ThroughputChart} 의 props. */
export interface ThroughputChartProps {
  days: readonly ThroughputDay[];
  metrics: readonly OpsMetric[];
  className?: string;
}

/** 일별 완료 · 실패 Job 건수와 완료율 추이. 하단에 운영 지표 배치. */
export function ThroughputChart({ days, metrics, className }: ThroughputChartProps) {
  return (
    <Card className={className}>
      <CardHeader>
        <CardTitle className="text-lg">Pipeline 처리 추이</CardTitle>
        <CardDescription>
          일별 완료 · 실패 Job 건수와 완료율 변화를 함께 확인합니다.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <EChart option={throughputOption(days)} height={260} />
      </CardContent>
      <CardFooter className="block border-t">
        <p className="text-muted-foreground mb-2 text-xs font-medium">운영 Metrics</p>
        <dl className="grid grid-cols-3">
          {metrics.map((metric) => (
            <div key={metric.label} className="min-w-0 border-l px-4">
              <dt className="text-muted-foreground text-xs">{metric.label}</dt>
              <dd className="mt-1 truncate text-lg font-semibold tabular-nums">{metric.value}</dd>
            </div>
          ))}
        </dl>
      </CardFooter>
    </Card>
  );
}

/** 왼쪽 건수 축과 오른쪽 % 축의 눈금 수. 같아야 보조선이 양쪽 눈금에 맞음. */
const TICKS = 4;

/** 완료율 선 색. 디자인 토큰이라 다크 모드 값으로 자동 전환. */
const RATE_COLOR = "var(--chart-2)";

/**
 * 처리 추이 차트 설정.
 *
 * @remarks
 * 처리 건이 없는 날의 완료율은 0% 가 아닌 `null`. 선을 끊어 실패 100% 인 날과 구분.
 */
function throughputOption(days: readonly ThroughputDay[]): EChartsOption {
  const totals = days.map((entry) => entry.done + entry.failed);
  const step = Math.max(1, Math.ceil(Math.max(0, ...totals) / TICKS));
  const rates = days.map((entry, index) =>
    totals[index] ? Math.round((entry.done / totals[index]) * 1000) / 10 : null,
  );
  const axisLabel = { color: ECHARTS_THEME.mutedForeground };
  const count = (value: unknown) => `${typeof value === "number" ? value : 0}건`;
  // 막대 사이 2px 간격. 쌓인 두 막대가 맞닿으면 경계가 흐려짐.
  const gap = { borderColor: ECHARTS_THEME.card, borderWidth: 1 };

  return {
    animationDuration: 500,
    aria: { enabled: true },
    grid: { top: 12, right: 4, bottom: 36, left: 4, containLabel: true },
    legend: {
      bottom: 0,
      right: 0,
      itemWidth: 12,
      itemHeight: 8,
      textStyle: { color: ECHARTS_THEME.foreground },
      data: [{ name: "완료", icon: "rect" }, { name: "실패", icon: "rect" }, { name: "완료율" }],
    },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      backgroundColor: ECHARTS_THEME.card,
      borderColor: ECHARTS_THEME.border,
      textStyle: { color: ECHARTS_THEME.foreground },
    },
    xAxis: {
      type: "category",
      data: days.map((entry) => day(entry.date).format("MM/DD")),
      axisLine: { lineStyle: { color: ECHARTS_THEME.border } },
      axisTick: { show: false },
      axisLabel,
    },
    yAxis: [
      {
        type: "value",
        min: 0,
        max: step * TICKS,
        interval: step,
        axisLabel,
        splitLine: { lineStyle: { color: ECHARTS_THEME.border } },
      },
      {
        type: "value",
        min: 0,
        max: 100,
        interval: 100 / TICKS,
        axisLabel: { ...axisLabel, formatter: "{value}%" },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: "완료",
        type: "bar",
        stack: "jobs",
        barMaxWidth: 24,
        data: days.map((entry) => entry.done),
        itemStyle: { ...gap, color: ECHARTS_THEME.primary },
        tooltip: { valueFormatter: count },
      },
      {
        name: "실패",
        type: "bar",
        stack: "jobs",
        barMaxWidth: 24,
        data: days.map((entry) => entry.failed),
        itemStyle: { ...gap, color: ECHARTS_THEME.destructive, borderRadius: [4, 4, 0, 0] },
        tooltip: { valueFormatter: count },
      },
      {
        name: "완료율",
        type: "line",
        yAxisIndex: 1,
        data: rates,
        symbolSize: 8,
        lineStyle: { width: 2 },
        itemStyle: { color: RATE_COLOR },
        tooltip: {
          valueFormatter: (value) => (typeof value === "number" ? `${value}%` : "-"),
        },
      },
    ],
  };
}
