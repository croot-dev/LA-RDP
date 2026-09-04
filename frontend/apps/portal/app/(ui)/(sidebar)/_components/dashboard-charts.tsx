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


export function createThroughputChartOption(): EChartsOption {
  return {
    animationDuration: 500,
    color: [ECHARTS_THEME.primary, ECHARTS_THEME.mutedForeground, ECHARTS_THEME.foreground],
    aria: { enabled: true, decal: { show: true } },
    grid: { top: 36, right: 44, bottom: 28, left: 40 },
    legend: { top: 0, right: 0, textStyle: { color: ECHARTS_THEME.mutedForeground } },
    tooltip: {
      trigger: "axis",
      backgroundColor: ECHARTS_THEME.card,
      borderColor: ECHARTS_THEME.border,
      textStyle: { color: ECHARTS_THEME.foreground },
    },
    xAxis: {
      type: "category",
      data: ["08/22", "08/23", "08/24", "08/25", "08/26", "08/27", "08/28"],
      axisLine: { lineStyle: { color: ECHARTS_THEME.border } },
      axisLabel: { color: ECHARTS_THEME.mutedForeground },
      axisTick: { show: false },
    },
    yAxis: [
      {
        type: "value",
        minInterval: 1,
        axisLabel: { color: ECHARTS_THEME.mutedForeground },
        splitLine: { lineStyle: { color: ECHARTS_THEME.border } },
      },
      {
        type: "value",
        min: 80,
        max: 100,
        axisLabel: { color: ECHARTS_THEME.mutedForeground, formatter: "{value}%" },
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
        itemStyle: { color: ECHARTS_THEME.destructive, borderRadius: [3, 3, 0, 0] },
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
        <EChart option={createThroughputChartOption()} />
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
