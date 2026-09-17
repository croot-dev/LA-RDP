"use client";
import type { EChartsOption } from "echarts";
import { EChart } from "@/components/ardp/echarts";
import { STAGE_LABEL } from "../../../_components/job-ui";
import type { ProcessingStage } from "./processing-data";

export function ProcessingChart({
  stages,
  mode,
}: {
  stages: ProcessingStage[];
  mode: "volume" | "time";
}) {
  const volume = mode === "volume";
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
        (stage) => `${STAGE_LABEL[stage.id]}${stage.total === null ? " (미집계)" : ""}`,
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
            stage.total === null
              ? null
              : stage[series.key as "completed" | "failed" | "running" | "waiting" | "aborted"],
          ),
        }))
      : [
          {
            name: "Step 경과 시간",
            type: "bar",
            barMaxWidth: 18,
            itemStyle: { color: "#526fbd" },
            data: stages.map((stage) => (stage.total === null ? null : stage.seconds)),
          },
        ],
  };
  return <EChart option={option} height={215} />;
}
