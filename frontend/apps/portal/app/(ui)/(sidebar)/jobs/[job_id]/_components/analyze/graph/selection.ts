import type { ECharts, GraphSeriesOption } from "echarts";
import { SERIES_ID } from "@/lib/charts/graph-runtime";

/** 읽을 대상을 강조하며 force 배치나 탐색 범위는 변경하지 않는다. */
export function highlightMeaningSelection(
  chart: ECharts,
  itemId: string | null,
  edgeId: string | null,
) {
  if (chart.isDisposed()) return;
  const series = (chart.getOption().series as GraphSeriesOption[]).find(
    (value) => value.id === SERIES_ID,
  );
  if (!series) return;
  for (const dataType of ["node", "edge"])
    chart.dispatchAction({ type: "downplay", seriesId: SERIES_ID, dataType });
  chart.dispatchAction({
    type: "unselect",
    seriesId: SERIES_ID,
    dataIndex: (series.data ?? []).map((_, index) => index),
  });
  const node =
    series.data?.findIndex(
      (value) => value && typeof value === "object" && "id" in value && value.id === itemId,
    ) ?? -1;
  const edge = series.links?.findIndex((value) => value.id === edgeId) ?? -1;
  if (node >= 0) {
    chart.dispatchAction({ type: "select", seriesId: SERIES_ID, dataIndex: node });
    chart.dispatchAction({
      type: "highlight",
      seriesId: SERIES_ID,
      dataType: "node",
      dataIndex: node,
    });
  } else if (edge >= 0) {
    chart.dispatchAction({
      type: "highlight",
      seriesId: SERIES_ID,
      dataType: "edge",
      dataIndex: edge,
    });
  }
}
