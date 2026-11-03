import type { ECharts } from "echarts";
import { SERIES_ID } from "@/lib/charts/graph-runtime";

type Point = [number, number];
interface Bounds {
  x: number;
  y: number;
  width: number;
  height: number;
}
interface Graphic {
  ignore: boolean;
  parent?: Graphic | null;
  hoverState?: number;
  selected?: boolean;
  currentStates?: string[];
  _normalState?: { ignore?: boolean };
  attr(value: { ignore: boolean }): void;
  getBoundingRect(): Bounds;
  transformCoordToGlobal(x: number, y: number): number[];
  getTextContent(): Graphic | undefined;
  getSymbolPath?(): Graphic;
  childOfName?(name: string): Graphic | undefined;
  pointAt?(percent: number): number[];
}
interface RuntimeData {
  count(): number;
  getId(index: number): string;
  getRawDataItem(index: number): unknown;
  getItemGraphicEl(index: number): Graphic | undefined;
}
interface RuntimeChart {
  getModel(): {
    getSeriesByIndex(index: number):
      | {
          getData(): RuntimeData;
          getEdgeData(): RuntimeData;
        }
      | undefined;
  };
}
interface Candidate {
  id: string;
  label: Graphic;
  bounds: Bounds;
  length: number;
  width: number;
  baseline: boolean;
  aggregate: boolean;
  forced: boolean;
}

const history = new WeakMap<ECharts, { expanded: boolean; shown: Set<string> }>();
const record = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object";
const finite = (point: number[]): point is Point =>
  point.length >= 2 && Number.isFinite(point[0]) && Number.isFinite(point[1]);

function hidden(element: Graphic) {
  let current: Graphic | null | undefined = element;
  while (current) {
    if (current.ignore) return true;
    current = current.parent;
  }
  return false;
}

function projectedBounds(element: Graphic): Bounds | null {
  const box = element.getBoundingRect();
  const points = [
    [box.x, box.y],
    [box.x + box.width, box.y],
    [box.x, box.y + box.height],
    [box.x + box.width, box.y + box.height],
  ].map(([x, y]) => element.transformCoordToGlobal(x, y));
  if (!points.every(finite)) return null;
  const x = Math.min(...points.map((point) => point[0]));
  const y = Math.min(...points.map((point) => point[1]));
  return {
    x,
    y,
    width: Math.max(...points.map((point) => point[0])) - x,
    height: Math.max(...points.map((point) => point[1])) - y,
  };
}

function overlaps(a: Bounds, b: Bounds, gap = 4) {
  return (
    a.x < b.x + b.width + gap &&
    a.x + a.width + gap > b.x &&
    a.y < b.y + b.height + gap &&
    a.y + a.height + gap > b.y
  );
}

function inside(box: Bounds, width: number, height: number) {
  return (
    box.x >= 8 && box.y >= 8 && box.x + box.width <= width - 8 && box.y + box.height <= height - 8
  );
}

/** Hidden ECharts labels have stale transforms; measure at the native curve midpoint instead. */
function edgeGeometry(element: Graphic, label: Graphic) {
  const line = element.childOfName?.("line");
  if (!line?.pointAt) return null;
  const sample = [0, 0.25, 0.49, 0.5, 0.51, 0.75, 1].map((at) => {
    const point = line.pointAt!(at);
    return line.transformCoordToGlobal(point[0], point[1]);
  });
  if (!sample.every(finite)) return null;
  const length = sample
    .slice(1)
    .reduce(
      (sum, point, index) =>
        sum + Math.hypot(point[0] - sample[index][0], point[1] - sample[index][1]),
      0,
    );
  const angle = Math.atan2(sample[4][1] - sample[2][1], sample[4][0] - sample[2][0]);
  const metrics = label.getBoundingRect();
  // Native graph labels cancel viewport scale, so their local text metrics are screen pixels.
  const width =
    Math.abs(Math.cos(angle)) * metrics.width + Math.abs(Math.sin(angle)) * metrics.height;
  const height =
    Math.abs(Math.sin(angle)) * metrics.width + Math.abs(Math.cos(angle)) * metrics.height;
  if (![length, width, height].every(Number.isFinite)) return null;
  return {
    length,
    width: metrics.width,
    bounds: { x: sample[3][0] - width / 2, y: sample[3][1] - height / 2, width, height },
  };
}

function showLabel(label: Graphic, normal: boolean, forced: boolean) {
  // ECharts restores this saved normal value after mouseout/downplay. Updating only ignore
  // would restore the obsolete pre-zoom visibility, or capture hover visibility as normal.
  if (forced || label.currentStates?.length) {
    label._normalState ??= {};
    label._normalState.ignore = !normal;
  }
  const ignore = !(normal || forced);
  if (label.ignore !== ignore) label.attr({ ignore });
}

/** Updates label visibility only; native force coordinates, paths and label placement stay intact. */
export function updateEdgeLabels(chart: ECharts, relativeZoom: number): void {
  if (chart.isDisposed()) return;
  const series = chart.getOption().series;
  if (!Array.isArray(series)) return;
  const index = series.findIndex((value: unknown) => record(value) && value.id === SERIES_ID);
  if (index < 0) return;
  const model = (chart as unknown as RuntimeChart).getModel().getSeriesByIndex(index);
  if (!model) return;
  const previous = history.get(chart);
  const expanded =
    Number.isFinite(relativeZoom) &&
    (previous?.expanded ? relativeZoom > 1.15 : relativeZoom >= 1.25);
  const nodes = model.getData();
  const obstacles: Bounds[] = [];
  for (let i = 0; i < nodes.count(); i++) {
    const element = nodes.getItemGraphicEl(i);
    if (!element || hidden(element)) continue;
    const symbol = element.getSymbolPath?.() ?? element;
    const symbolBounds = projectedBounds(symbol);
    if (symbolBounds) obstacles.push(symbolBounds);
    const label = symbol.getTextContent();
    if (label && !label.ignore) {
      const bounds = projectedBounds(label);
      if (bounds) obstacles.push(bounds);
    }
  }
  const candidates: Candidate[] = [];
  const edges = model.getEdgeData();
  for (let i = 0; i < edges.count(); i++) {
    const element = edges.getItemGraphicEl(i);
    const label = element?.getTextContent();
    const raw = edges.getRawDataItem(i);
    if (!element || !label || !record(raw)) continue;
    const baseline = record(raw.label) && raw.label.show === true;
    const eligible =
      baseline ||
      (record(raw.emphasis) && record(raw.emphasis.label) && raw.emphasis.label.show === true);
    if (hidden(element) || !eligible || typeof raw.name !== "string" || !raw.name) {
      showLabel(label, false, false);
      continue;
    }
    const geometry = edgeGeometry(element, label);
    if (!geometry) {
      showLabel(label, false, false);
      continue;
    }
    const id = edges.getId(i);
    candidates.push({
      id,
      label,
      ...geometry,
      baseline,
      aggregate: id.startsWith("aggregate:"),
      forced: element.hoverState === 2 || element.selected === true,
    });
  }
  const forcedBounds = candidates
    .filter((candidate) => candidate.forced)
    .map((candidate) => candidate.bounds);
  const accepted: Bounds[] = [];
  const shown = new Set<string>();
  candidates.sort(
    (a, b) =>
      Number(b.forced) - Number(a.forced) ||
      Number(b.aggregate) - Number(a.aggregate) ||
      Number(b.baseline) - Number(a.baseline) ||
      Number(previous?.shown.has(b.id) ?? false) - Number(previous?.shown.has(a.id) ?? false) ||
      b.length - a.length ||
      a.id.localeCompare(b.id),
  );
  for (const candidate of candidates) {
    const fits =
      inside(candidate.bounds, chart.getWidth(), chart.getHeight()) &&
      candidate.length >= candidate.width + (previous?.shown.has(candidate.id) ? 20 : 28);
    const normal =
      (candidate.baseline || expanded) &&
      fits &&
      !obstacles.some((box) => overlaps(candidate.bounds, box)) &&
      !accepted.some((box) => overlaps(candidate.bounds, box)) &&
      !forcedBounds.some((box) => box !== candidate.bounds && overlaps(candidate.bounds, box));
    showLabel(candidate.label, normal, candidate.forced);
    if (normal) {
      shown.add(candidate.id);
      accepted.push(candidate.bounds);
    }
  }
  history.set(chart, { expanded, shown });
}
