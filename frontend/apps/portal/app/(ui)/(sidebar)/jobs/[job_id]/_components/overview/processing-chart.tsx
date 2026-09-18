"use client";
import type { EChartsOption } from "echarts";
import { EChart } from "@/components/ardp/echarts";
import { STAGE_LABEL } from "../../../_components/job-ui";
/* eslint-disable @typescript-eslint/no-explicit-any */

export function ProcessingChart({ stages, mode }: { stages: any[]; mode: "volume" | "time" }) {
  const volume = mode === "volume";
  if (
    !stages.some((stage) => (volume ? stage.counts.total != null : stage.elapsed_seconds != null))
  ) {
    return (
      <div className="text-muted-foreground flex h-[215px] items-center justify-center text-sm">
        {volume ? "처리 통계 없음" : "경과 시간 정보 없음"}
      </div>
    );
  }
  const option: EChartsOption = {
    aria: { enabled: true },
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, renderMode: "richText" },
    legend: {
      bottom: 0,
      itemWidth: 9,
      itemHeight: 9,
      textStyle: { color: "#8491a5", fontSize: 11 },
    },
    grid: { left: 115, right: 35, top: 15, bottom: 55 },
    xAxis: {
      type: "value",
      name: volume ? "건" : "초",
      axisLabel: { color: "#8491a5" },
      splitLine: { lineStyle: { color: "#8491a522" } },
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: stages.map(
        (stage) =>
          `${STAGE_LABEL[stage.id] ?? stage.id}${(volume ? stage.counts.total : stage.elapsed_seconds) == null ? " (미집계)" : ""}`,
      ),
      axisTick: { show: false },
      axisLine: { show: false },
      axisLabel: { color: "#8491a5", fontSize: 11 },
    },
    series: volume
      ? [
          { name: "완료", key: "completed", color: "#3f9a7c" },
          { name: "실패", key: "failed", color: "#c95a66" },
          { name: "처리 중", key: "running", color: "#526fbd" },
          { name: "대기", key: "waiting", color: "#a7b4c8" },
          { name: "중단", key: "aborted", color: "#c58b32" },
        ].map((series) => ({
          name: series.name,
          type: "bar" as const,
          stack: "documents",
          barMaxWidth: 18,
          itemStyle: { color: series.color },
          data: stages.map((stage) =>
            stage.counts.total === null
              ? null
              : series.key === "waiting"
                ? stage.counts.registered + stage.counts.requested
                : stage.counts[series.key],
          ),
        }))
      : [
          {
            name: "Step 경과 시간",
            type: "bar",
            barMaxWidth: 18,
            itemStyle: { color: "#526fbd" },
            data: stages.map((stage) =>
              stage.counts.total === null ? null : (stage.elapsed_seconds ?? null),
            ),
          },
        ],
  };
  return <EChart option={option} height={215} />;
}
