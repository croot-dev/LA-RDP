"use client";

import type { EChartsOption } from "echarts";
import { BarChart, LineChart } from "echarts/charts";
import {
  AriaComponent,
  GridComponent,
  LegendComponent,
  TooltipComponent,
} from "echarts/components";
import * as echarts from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import ReactEChartsCore from "echarts-for-react/lib/core";

import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

echarts.use([
  BarChart,
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  AriaComponent,
  SVGRenderer,
]);

const CHART_COLORS = {
  primary: "var(--primary)",
  mutedForeground: "var(--muted-foreground)",
  destructive: "var(--destructive)",
  border: "var(--border)",
  card: "var(--card)",
  foreground: "var(--foreground)",
} as const;

export function createThroughputChartOption(): EChartsOption {
  return {
    animationDuration: 500,
    color: [CHART_COLORS.primary, CHART_COLORS.mutedForeground, CHART_COLORS.foreground],
    aria: { enabled: true, decal: { show: true } },
    grid: { top: 36, right: 44, bottom: 28, left: 40 },
    legend: { top: 0, right: 0, textStyle: { color: CHART_COLORS.mutedForeground } },
    tooltip: {
      trigger: "axis",
      backgroundColor: CHART_COLORS.card,
      borderColor: CHART_COLORS.border,
      textStyle: { color: CHART_COLORS.foreground },
    },
    xAxis: {
      type: "category",
      data: ["08/22", "08/23", "08/24", "08/25", "08/26", "08/27", "08/28"],
      axisLine: { lineStyle: { color: CHART_COLORS.border } },
      axisLabel: { color: CHART_COLORS.mutedForeground },
      axisTick: { show: false },
    },
    yAxis: [
      {
        type: "value",
        minInterval: 1,
        axisLabel: { color: CHART_COLORS.mutedForeground },
        splitLine: { lineStyle: { color: CHART_COLORS.border } },
      },
      {
        type: "value",
        min: 80,
        max: 100,
        axisLabel: { color: CHART_COLORS.mutedForeground, formatter: "{value}%" },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        name: "완료",
        type: "bar",
        stack: "jobs",
        barMaxWidth: 24,
        data: [12, 15, 14, 18, 16, 17, 16],
        itemStyle: { borderRadius: [3, 3, 0, 0] },
      },
      {
        name: "실패",
        type: "bar",
        stack: "jobs",
        barMaxWidth: 24,
        data: [1, 0, 1, 2, 1, 0, 1],
        itemStyle: { color: CHART_COLORS.destructive, borderRadius: [3, 3, 0, 0] },
      },
      {
        name: "완료율",
        type: "line",
        yAxisIndex: 1,
        smooth: true,
        symbolSize: 7,
        data: [92.3, 100, 93.3, 90, 94.1, 100, 94.1],
      },
    ],
  };
}

export function PipelineThroughputChart() {
  return (
    <Card className="h-full">
      <CardHeader>
        <CardTitle>7일 Pipeline 처리 추이</CardTitle>
        <CardDescription>일별 완료·실패 건수와 완료율 변화를 함께 확인합니다.</CardDescription>
      </CardHeader>
      <CardContent>
        <ReactEChartsCore
          echarts={echarts}
          option={createThroughputChartOption()}
          opts={{ renderer: "svg" }}
          notMerge
          lazyUpdate
          style={{ height: 300 }}
        />
      </CardContent>
      <CardFooter className="block border-t pt-5">
        <p className="text-muted-foreground mb-3 text-xs font-medium">운영 Metrics</p>
        <div className="grid grid-cols-3 divide-x">
          <div>
            <p className="text-muted-foreground text-xs">처리 파일</p>
            <p className="mt-1 text-lg font-semibold">2,140</p>
          </div>
          <div className="pl-5">
            <p className="text-muted-foreground text-xs">관계 Pair</p>
            <p className="mt-1 text-lg font-semibold">12,482</p>
          </div>
          <div className="pl-5">
            <p className="text-muted-foreground text-xs">컴포넌트</p>
            <p className="mt-1 text-lg font-semibold">4/5 정상</p>
          </div>
        </div>
      </CardFooter>
    </Card>
  );
}
