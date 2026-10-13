"use client";
import type { EChartsOption } from "echarts";
import { EChart } from "@/components/ardp/echarts";
import day from "@/lib/dayjs";
import { escapeHtml } from "@/lib/escape-html";
import { formatDuration, formatWhen } from "@/lib/format";
import { STAGE_LABEL } from "../../../_components/job-ui";
/* eslint-disable @typescript-eslint/no-explicit-any */

/** 경과 시간 축의 단위와 표시 이름. 큰 단위부터 */
const TIME_UNITS = [
  ["hours", "시간"],
  ["minutes", "분"],
  ["seconds", "초"],
] as const;

export function ProcessingChart({ stages, mode }: { stages: any[]; mode: "volume" | "time" }) {
  const volume = mode === "volume";
  const longest = day.duration(
    Math.max(0, ...stages.map((stage) => stage.elapsed_seconds ?? 0)),
    "seconds",
  );
  // 가장 긴 단계가 1 이상이 되는 가장 큰 단위
  const [unit, unitLabel] =
    TIME_UNITS.find(([candidate]) => longest.as(candidate) >= 1) ?? TIME_UNITS[2];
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
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "shadow" },
      renderMode: volume ? "richText" : "html",
      ...(volume
        ? {}
        : {
            formatter: (params: any) => {
              const point = Array.isArray(params) ? params[0] : params;
              const stage = stages[point?.dataIndex];
              if (!stage) return "";

              const label = escapeHtml(STAGE_LABEL[stage.id] ?? stage.id);
              const elapsed = escapeHtml(
                stage.elapsed_seconds == null ? "미집계" : formatDuration(stage.elapsed_seconds),
              );
              const started = escapeHtml(formatWhen(stage.started_at));
              const finished = escapeHtml(formatWhen(stage.finished_at));

              return `<div style="font-size: 12px; line-height: 1.5;">
                <div style="font-size:1.2em"><strong>${label}</strong></div>
                <div style="margin-bottom: 0.5em;"><strong>${elapsed}</strong></div>
                <div>시작 시각 : ${started}</div>
                <div>종료 시각 : ${finished}</div>
              </div>`;
            },
          }),
    },
    legend: {
      bottom: 0,
      itemWidth: 9,
      itemHeight: 9,
      textStyle: { color: "#8491a5", fontSize: 11 },
    },
    grid: { left: 55, right: 40, top: 15, bottom: 55 },
    xAxis: {
      type: "value",
      name: volume ? "건" : unitLabel,
      axisLabel: { color: "#8491a5" },
      splitLine: { lineStyle: { color: "#8491a522" } },
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: stages.map(
        (stage) =>
          `${STAGE_LABEL[stage.id] ?? stage.id}${(volume ? stage.counts.total : stage.elapsed_seconds) == null ? "\n(미집계)" : ""}`,
      ),
      axisTick: { show: false },
      axisLine: { show: false },
      axisLabel: { color: "#8491a5", fontSize: 11, lineHeight: 12 },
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
            tooltip: {
              valueFormatter: (value) =>
                typeof value === "number"
                  ? formatDuration(day.duration(value, unit).asSeconds())
                  : "-",
            },
            data: stages.map((stage) =>
              stage.counts.total === null || stage.elapsed_seconds == null
                ? null
                : day.duration(stage.elapsed_seconds, "seconds").as(unit),
            ),
          },
        ],
  };
  return <EChart option={option} height={215} />;
}
