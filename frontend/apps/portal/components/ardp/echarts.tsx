"use client";

import type { ECharts, EChartsOption } from "echarts";
import ReactEChartsCore from "echarts-for-react/lib/core";

import { echarts } from "@/lib/charts/echarts";

export function EChart({
  option,
  height = 300,
  className,
  onEvents,
  notMerge = true,
  onChartReady,
  lazyUpdate = true,
  renderer = "svg",
}: {
  option: EChartsOption;
  height?: number;
  className?: string;
  /**
   * echarts 이벤트 핸들러. 키는 `graphroam` 처럼 echarts 가 정의한 이벤트 이름.
   *
   * @remarks
   * 이벤트마다 params 모양이 달라 공통 타입이 없다. 받는 쪽에서 필요한 필드를 좁혀 쓴다.
   */
  onEvents?: Record<string, (params: Record<string, unknown>) => void>;
  /** 기존 차트의 이동·확대 상태를 유지해야 하면 `false`. */
  notMerge?: boolean;
  /** 선택·뷰포트 조작을 데이터 재설정 없이 수행할 때 사용한다. */
  onChartReady?: (chart: ECharts) => void;
  /** 준비 직후 선택 액션을 실행하는 차트는 초기 렌더를 동기적으로 완료한다. */
  lazyUpdate?: boolean;
  renderer?: "canvas" | "svg";
}) {
  return (
    <ReactEChartsCore
      className={className}
      echarts={echarts}
      option={option}
      notMerge={notMerge}
      lazyUpdate={lazyUpdate}
      opts={{ renderer }}
      style={{ height }}
      onEvents={onEvents}
      onChartReady={onChartReady}
    />
  );
}
