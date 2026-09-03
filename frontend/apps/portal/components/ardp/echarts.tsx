"use client";

import type { EChartsOption } from "echarts";
import ReactEChartsCore from "echarts-for-react/lib/core";

import { echarts } from "@/lib/charts/echarts";

export function EChart({
  option,
  height = 300,
  className,
}: {
  option: EChartsOption;
  height?: number;
  className?: string;
}) {
  return (
    <ReactEChartsCore
      className={className}
      echarts={echarts}
      option={option}
      notMerge
      lazyUpdate
      opts={{ renderer: "svg" }}
      style={{ height }}
    />
  );
}
