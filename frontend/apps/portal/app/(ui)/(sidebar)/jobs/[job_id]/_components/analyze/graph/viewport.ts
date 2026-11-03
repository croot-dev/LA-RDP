import type { ECharts } from "echarts";
import {
  fitGraphViewport,
  getGraphViewport,
  getRuntimeNodePositions,
  restoreGraphViewport,
  SERIES_ID,
  zoomGraphViewport,
} from "@/lib/charts/graph-runtime";

export interface GraphViewState {
  viewport: NonNullable<ReturnType<typeof getGraphViewport>>;
  baseZoom: number;
  expanded: boolean;
  positions: Map<string, { x: number; y: number }>;
  pixelScale: number;
  openedGroups: string[];
}

function pixelScale(chart: ECharts) {
  const a = chart.convertToPixel({ seriesId: SERIES_ID }, [0, 0]);
  const b = chart.convertToPixel({ seriesId: SERIES_ID }, [1, 0]);
  return Math.hypot(b[0] - a[0], b[1] - a[1]);
}

export function rememberGraphView(
  chart: ECharts,
  baseZoom: number,
  expanded: boolean,
  openedGroups: ReadonlySet<string> = new Set(),
): GraphViewState | null {
  const viewport = getGraphViewport(chart);
  if (!viewport) return null;
  return {
    viewport,
    baseZoom,
    expanded,
    openedGroups: [...openedGroups],
    pixelScale: pixelScale(chart),
    positions: new Map(
      getRuntimeNodePositions(chart, true).map(({ id, position }) => [
        id,
        { x: position[0], y: position[1] },
      ]),
    ),
  };
}

/** 노드를 추가하면 ECharts 좌표 범위가 바뀌므로 실제 화면 배율까지 보정한다. */
export function restoreSemanticGraph(chart: ECharts, saved: GraphViewState) {
  const current = getGraphViewport(chart);
  const scale = pixelScale(chart);
  if (!current || !scale) return saved.baseZoom;
  restoreGraphViewport(chart, {
    center: saved.viewport.center,
    zoom: (current.zoom * saved.pixelScale) / scale,
  });
  return saved.baseZoom * (getGraphViewport(chart)!.zoom / saved.viewport.zoom);
}

export function fitSemanticGraph(chart: ECharts, focusedId?: string) {
  if (!fitGraphViewport(chart, focusedId)) return;
  const count = getRuntimeNodePositions(chart).length;
  const fitted = getGraphViewport(chart)?.zoom ?? 1;
  // 소수 노드는 화면 끝까지 벌리지 않고, 밀집된 그래프에는 배치 공간을 확보한다.
  const spacing = count <= 20 ? 0.82 : count <= 50 ? 0.9 : 1;
  // 관계 묶음에서 세부 항목을 펼칠 확대 여유를 남긴다.
  zoomGraphViewport(chart, Math.min(2, fitted * spacing) / fitted);
}
