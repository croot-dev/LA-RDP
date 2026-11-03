"use client";

import type { ECharts } from "echarts";
import { useEffect, type RefObject } from "react";
import { getGraphViewport } from "@/lib/charts/graph-runtime";
import { updateEdgeLabels } from "./edge-labels";

/** force·확대·선택이 반영된 화면 좌표로 한 프레임에 한 번만 라벨을 정리한다. */
export function useEdgeLabels(chart: ECharts | null, baseZoom: RefObject<number | null>) {
  useEffect(() => {
    if (!chart || chart.isDisposed()) return;
    let frame: number | null = null;
    const refresh = () => {
      if (frame !== null || chart.isDisposed()) return;
      frame = requestAnimationFrame(() => {
        frame = null;
        if (chart.isDisposed()) return;
        const zoom = getGraphViewport(chart)?.zoom;
        if (zoom) updateEdgeLabels(chart, zoom / (baseZoom.current ?? zoom));
      });
    };
    const events = [
      "rendered",
      "graphroam",
      "updated",
      "mouseover",
      "mouseout",
      "highlight",
      "downplay",
      "selectchanged",
    ];
    for (const event of events) chart.on(event, refresh);
    refresh();
    return () => {
      if (frame !== null) cancelAnimationFrame(frame);
      for (const event of events) chart.off(event, refresh);
    };
  }, [chart, baseZoom]);
}
