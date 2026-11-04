import type { ECharts } from "echarts";

export const SERIES_ID = "relations";

/** 그래프 확대 배율 범위. 옵션의 `scaleLimit`과 확대 버튼 비활성 기준이 같은 값 사용. */
export const MIN_GRAPH_ZOOM = 0.35;
export const MAX_GRAPH_ZOOM = 4;
/** 확대 버튼·키 한 번의 배율. 축소는 역수. */
export const GRAPH_ZOOM_STEP = 1.25;
type Point = [number, number];
type Viewport = { zoom: number; center: Point };
type PointerChecker = (event: { type?: string }, x: number, y: number) => boolean;

interface RuntimeData {
  count: () => number;
  getId: (index: number) => string;
  getItemLayout: (index: number) => unknown;
  getRawDataItem: (index: number) => unknown;
  getItemGraphicEl: (index: number) => RuntimeElement | undefined;
}

interface RuntimeElement {
  ignore: boolean;
  attr: (attributes: { ignore: boolean }) => void;
}

interface RuntimeModel {
  getData: () => RuntimeData;
  forceLayout?: { setFixed: (index: number) => void };
  getGraph: () => {
    eachEdge: (
      callback: (edge: {
        node1: { id: string };
        node2: { id: string };
        getGraphicEl: () => RuntimeElement | undefined;
      }) => void,
    ) => void;
  };
}

interface RuntimeChart {
  getModel: () => {
    getSeriesByIndex: (index: number) => RuntimeModel | undefined;
  };
  getViewOfSeriesModel: (model: RuntimeModel) => {
    _controller: {
      trigger: (event: "pan" | "zoom", payload: Record<string, number>) => void;
      pointerChecker?: PointerChecker;
      setPointerChecker: (checker: PointerChecker) => void;
    };
  };
}

const visibility = new WeakMap<ECharts, Set<string>>();
const canvasWheelZoom = new WeakSet<ECharts>();

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function point(value: unknown): Point | null {
  return Array.isArray(value) &&
    value.length >= 2 &&
    typeof value[0] === "number" &&
    Number.isFinite(value[0]) &&
    typeof value[1] === "number" &&
    Number.isFinite(value[1])
    ? [value[0], value[1]]
    : null;
}

function graphSeries(chart: ECharts) {
  if (chart.isDisposed()) return null;
  const series = chart.getOption().series;
  if (!Array.isArray(series)) return null;
  const index = series.findIndex((item: unknown) => record(item) && item.id === SERIES_ID);
  const option: unknown = series[index];
  return index >= 0 && record(option) ? { index, option } : null;
}

function clampZoom(zoom: number) {
  return Math.min(MAX_GRAPH_ZOOM, Math.max(MIN_GRAPH_ZOOM, zoom));
}

function runtimeModel(chart: ECharts) {
  const series = graphSeries(chart);
  return series
    ? (chart as unknown as RuntimeChart).getModel().getSeriesByIndex(series.index)
    : undefined;
}

/** 노드 바깥 여백에서도 네이티브 휠 줌을 허용한다. 드래그의 대상 판정은 유지한다. */
export function enableGraphCanvasWheelZoom(chart: ECharts): void {
  if (chart.isDisposed() || canvasWheelZoom.has(chart)) return;
  canvasWheelZoom.add(chart);
  let applied: PointerChecker | undefined;
  const update = () => {
    const model = runtimeModel(chart);
    if (!model) return;
    const controller = (chart as unknown as RuntimeChart).getViewOfSeriesModel(model)._controller;
    if (applied && controller.pointerChecker === applied) return;
    const original = controller.pointerChecker;
    applied = (event, x, y) =>
      event.type === "mousewheel"
        ? model.getData().count() > 0 &&
          x >= 0 &&
          y >= 0 &&
          x <= chart.getWidth() &&
          y <= chart.getHeight()
        : (original?.(event, x, y) ?? false);
    controller.setPointerChecker(applied);
  };
  update();
  // setOption·resize는 ECharts의 포인터 판정을 다시 만들므로 캔버스 범위를 복원한다.
  chart.on("updated", update);
}

function applyVisibility(chart: ECharts) {
  const model = runtimeModel(chart);
  const kinds = visibility.get(chart);
  if (!model || !kinds) return;
  const data = model.getData();
  const hidden = new Set<string>();
  for (let index = 0; index < data.count(); index += 1) {
    const node = data.getRawDataItem(index);
    const ignore = record(node) && typeof node.category === "string" && !kinds.has(node.category);
    if (ignore) hidden.add(data.getId(index));
    const element = data.getItemGraphicEl(index);
    if (element && element.ignore !== ignore) element.attr({ ignore });
  }
  model.getGraph().eachEdge((edge) => {
    const ignore = hidden.has(edge.node1.id) || hidden.has(edge.node2.id);
    const element = edge.getGraphicEl();
    if (element && element.ignore !== ignore) element.attr({ ignore });
  });
}

/** 노출만 바꾼다. legend 필터는 force를 다시 만들므로 렌더 요소를 숨겨 배치를 유지한다. */
export function setGraphVisibleKinds(chart: ECharts, kinds: readonly string[]): void {
  if (chart.isDisposed()) return;
  if (!visibility.has(chart)) {
    // 테마/크기 변경으로 그래픽 요소가 갱신되어도 표시 상태를 복원한다.
    chart.on("updated", () => applyVisibility(chart));
  }
  visibility.set(chart, new Set(kinds));
  chart.dispatchAction({ type: "hideTip" });
  applyVisibility(chart);
}

/** 공개 옵션은 마우스 이동·확대 후의 center와 zoom을 포함한다. */
export function getGraphViewport(chart: ECharts): Viewport | null {
  const series = graphSeries(chart);
  if (!series) return null;
  const center =
    point(series.option.center) ??
    point(
      chart.convertFromPixel({ seriesId: SERIES_ID }, [
        chart.getWidth() / 2,
        chart.getHeight() / 2,
      ]),
    );
  if (!center) return null;
  const zoom = series.option.zoom;
  return {
    center,
    zoom: typeof zoom === "number" && Number.isFinite(zoom) && zoom > 0 ? zoom : 1,
  };
}

/** force가 계산하거나 사용자가 끌어 놓은 좌표를 읽는다. 초기 option의 x/y는 사용하지 않는다. */
export function getRuntimeNodePositions(
  chart: ECharts,
  includeHidden = false,
): { id: string; position: Point }[] {
  const series = graphSeries(chart);
  if (!series) return [];
  // ECharts 5.6은 실행 중 getModel/getItemLayout을 제공하지만 getModel의 공개 타입은
  // private다. force의 현재 좌표를 읽는 이 경계만 좁은 구조 타입으로 한정한다.
  const model = (chart as unknown as RuntimeChart).getModel().getSeriesByIndex(series.index);
  if (!model) return [];
  const data = model.getData();
  const positions: { id: string; position: Point }[] = [];
  for (let index = 0; index < data.count(); index += 1) {
    if (!includeHidden && data.getItemGraphicEl(index)?.ignore) continue;
    const position = point(data.getItemLayout(index));
    if (position) positions.push({ id: data.getId(index), position });
  }
  return positions;
}

/** 드래그가 끝난 노드만 고정한다. 나머지 노드는 기존 force 배치를 계속 사용한다. */
export function pinGraphNode(chart: ECharts, id: string): void {
  const model = runtimeModel(chart);
  if (!model?.forceLayout) return;
  const data = model.getData();
  for (let index = 0; index < data.count(); index++) {
    if (data.getId(index) !== id) continue;
    const raw = data.getRawDataItem(index);
    if (record(raw)) raw.fixed = true;
    model.forceLayout.setFixed(index);
    return;
  }
}

function updateViewport(chart: ECharts, viewport: Viewport) {
  const model = runtimeModel(chart);
  const current = getGraphViewport(chart);
  if (!model || !current) return;
  // ECharts 5.6의 graphRoam 액션만 호출하면 모델만 이동한다. 휠/팬과 동일한
  // 컨트롤러 경로로 화면 변환·노드 크기·연결선·라벨까지 갱신하되 force는 건드리지 않는다.
  // 이 내부 API 의존은 이 파일에 한정하며 실제 SVG/force 회귀 테스트로 검증한다.
  const controller = (chart as unknown as RuntimeChart).getViewOfSeriesModel(model)._controller;
  const center = point(chart.convertToPixel({ seriesId: SERIES_ID }, viewport.center));
  if (!center) return;
  const originX = chart.getWidth() / 2;
  const originY = chart.getHeight() / 2;
  controller.trigger("pan", { dx: originX - center[0], dy: originY - center[1] });
  controller.trigger("zoom", { scale: clampZoom(viewport.zoom) / current.zoom, originX, originY });
}

export function focusGraphNode(chart: ECharts, nodeId: string): boolean {
  const viewport = getGraphViewport(chart);
  const node = getRuntimeNodePositions(chart).find((item) => item.id === nodeId);
  if (!viewport || !node) return false;
  updateViewport(chart, { center: node.position, zoom: Math.max(1, viewport.zoom) });
  return true;
}

function nodeMargins(option: Record<string, unknown>) {
  const size = (value: unknown): number => {
    if (typeof value === "number" && Number.isFinite(value)) return Math.abs(value);
    if (Array.isArray(value)) return Math.max(0, ...value.map(size));
    return 0;
  };
  const nodes = Array.isArray(option.data) ? option.data : [];
  const largest = Math.max(
    size(option.symbolSize),
    ...nodes.map((node: unknown) => (record(node) ? size(node.symbolSize) : 0)),
  );
  const labels = [
    option.label,
    ...nodes.map((node: unknown) => (record(node) ? node.label : null)),
  ].filter((label): label is Record<string, unknown> => record(label) && label.show !== false);
  const labelWidth = Math.max(0, ...labels.map((label) => size(label.width)));
  const labelHeight = Math.max(
    0,
    ...labels.map(
      (label) =>
        size(label.distance) + Math.max(size(label.lineHeight), size(label.fontSize) * 1.5),
    ),
  );
  const radius = Math.max(24, largest / 2);
  // 라벨은 노드 바깥에 있고 배율과 함께 작아지지 않는다. 아래 조작 도구 및
  // 맞춤 직후 force가 안정화되는 동안의 이동까지 여유를 두어 잘림을 막는다.
  return { x: 32 + Math.max(radius, labelWidth / 2), y: 70 + radius + labelHeight };
}

export function fitGraphViewport(chart: ECharts, focusedNodeId?: string): boolean {
  const series = graphSeries(chart);
  const viewport = getGraphViewport(chart);
  const positions = getRuntimeNodePositions(chart);
  if (!series || !viewport || !positions.length) return false;
  const projected = positions
    .map(({ position }) => point(chart.convertToPixel({ seriesId: SERIES_ID }, position)))
    .filter((position): position is Point => position !== null);
  if (projected.length !== positions.length) return false;

  const xs = positions.map(({ position }) => position[0]);
  const ys = positions.map(({ position }) => position[1]);
  const focused = positions.find((node) => node.id === focusedNodeId);
  const center: Point = focused?.position ?? [
    (Math.min(...xs) + Math.max(...xs)) / 2,
    (Math.min(...ys) + Math.max(...ys)) / 2,
  ];
  const screenXs = projected.map(([x]) => x);
  const screenYs = projected.map(([, y]) => y);
  const focusPixel = focused
    ? point(chart.convertToPixel({ seriesId: SERIES_ID }, focused.position))
    : null;
  const width = focusPixel
    ? Math.max(...screenXs.map((x) => Math.abs(x - focusPixel[0]))) * 2
    : Math.max(...screenXs) - Math.min(...screenXs);
  const height = focusPixel
    ? Math.max(...screenYs.map((y) => Math.abs(y - focusPixel[1]))) * 2
    : Math.max(...screenYs) - Math.min(...screenYs);
  const margin = nodeMargins(series.option);
  const fit = Math.min(
    Math.max(1, chart.getWidth() - margin.x * 2) / Math.max(1, width),
    Math.max(1, chart.getHeight() - margin.y * 2) / Math.max(1, height),
  );
  updateViewport(chart, { center, zoom: positions.length === 1 ? 1 : viewport.zoom * fit });
  return true;
}

export function zoomGraphViewport(chart: ECharts, factor: number): void {
  if (!Number.isFinite(factor) || factor <= 0) return;
  const viewport = getGraphViewport(chart);
  if (viewport) updateViewport(chart, { ...viewport, zoom: viewport.zoom * factor });
}

export function restoreGraphViewport(chart: ECharts, viewport: Viewport): void {
  if (!point(viewport.center) || !Number.isFinite(viewport.zoom) || viewport.zoom <= 0) return;
  updateViewport(chart, viewport);
}
