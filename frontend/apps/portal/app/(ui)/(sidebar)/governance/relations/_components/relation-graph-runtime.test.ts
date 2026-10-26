import { init, type ECharts } from "echarts";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  fitGraphViewport,
  focusGraphNode,
  getGraphViewport,
  getRuntimeNodePositions,
  setGraphVisibleKinds,
  SERIES_ID,
  zoomGraphViewport,
} from "./relation-graph-runtime";
import { RELATION_KINDS } from "./relation-selection";

const charts: ECharts[] = [];

function createGraph(layout: "force" | "none" = "none") {
  const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  charts.push(chart);
  chart.setOption({
    animation: false,
    series: [
      {
        id: SERIES_ID,
        type: "graph",
        layout,
        left: 40,
        right: 40,
        top: 40,
        bottom: 40,
        roam: true,
        selectedMode: "single",
        symbolSize: 44,
        nodeScaleRatio: 0,
        force: { layoutAnimation: false, repulsion: 150, edgeLength: 160 },
        data: [
          { id: "term:1", name: "같은 이름", x: 0, y: 0 },
          { id: "rule:1", name: "같은 이름", x: 300, y: 200 },
          { id: "term:2", name: "다른 용어", x: 600, y: 0 },
        ],
        links: [
          { source: "term:1", target: "rule:1" },
          { source: "rule:1", target: "term:2" },
        ],
      },
    ],
  });
  return chart;
}

afterEach(() => {
  vi.restoreAllMocks();
  charts.splice(0).forEach((chart) => chart.dispose());
});

describe("관계도 화면 이동", () => {
  it("확대·맞춤·이동·필터가 force를 다시 만들거나 step을 실행하지 않고 실제 SVG를 이동한다", () => {
    const chart = createVisibilityGraph("force");
    const model = graphModel(chart);
    const solver = model.forceLayout;
    const step = vi.spyOn(solver, "step");
    const update = vi.spyOn(chart, "setOption");
    const positions = getRuntimeNodePositions(chart);

    zoomGraphViewport(chart, 1.25);
    zoomGraphViewport(chart, 0.8);
    fitGraphViewport(chart);
    setGraphVisibleKinds(chart, ["term", "expression"]);
    focusGraphNode(chart, "term:1");
    chart.renderToSVGString();
    const rendered = model.getData().getItemGraphicEl(1).transformCoordToGlobal(0, 0);
    expect(rendered[0]).toBeCloseTo(400);
    expect(rendered[1]).toBeCloseTo(300);
    setGraphVisibleKinds(chart, RELATION_KINDS);

    expect(getRuntimeNodePositions(chart)).toEqual(positions);
    expect(graphModel(chart).forceLayout).toBe(solver);
    expect(step).not.toHaveBeenCalled();
    expect(update).not.toHaveBeenCalled();
  });

  it("같은 이름의 노드도 ID로 찾아 실제 화면 중앙으로 이동한다", () => {
    const chart = createGraph();
    const selected = getRuntimeNodePositions(chart).find((node) => node.id === "term:1")!;
    const before = chart.convertToPixel({ seriesId: SERIES_ID }, selected.position);
    expect(before[0]).not.toBeCloseTo(400);
    expect(focusGraphNode(chart, "term:1")).toBe(true);
    const after = chart.convertToPixel({ seriesId: SERIES_ID }, selected.position);
    expect(after[0]).toBeCloseTo(400);
    expect(after[1]).toBeCloseTo(300);
    expect(chart.renderToSVGString()).not.toMatch(/NaN|Infinity/);
  });

  it("확대와 전체 맞춤은 데이터·간선을 유지하고 현재 배치를 화면 안으로 옮긴다", () => {
    const chart = createGraph();
    const before = chart.getOption().series;
    focusGraphNode(chart, "term:2");
    const focusedCenter = getGraphViewport(chart)!.center;
    zoomGraphViewport(chart, 2);
    expect(getGraphViewport(chart)).toEqual({ center: focusedCenter, zoom: 2 });
    expect(fitGraphViewport(chart)).toBe(true);
    for (const node of getRuntimeNodePositions(chart)) {
      const [x, y] = chart.convertToPixel({ seriesId: SERIES_ID }, node.position);
      expect(x).toBeGreaterThan(40);
      expect(x).toBeLessThan(760);
      expect(y).toBeGreaterThan(40);
      expect(y).toBeLessThan(560);
    }
    const original = (before as { data: unknown; links: unknown }[])[0];
    expect(chart.getOption().series).toMatchObject([
      { data: original.data, links: original.links },
    ]);
  });

  it("force의 현재 좌표를 읽고 선택·강조 액션은 배치와 확대 상태를 바꾸지 않는다", () => {
    const chart = createGraph("force");
    const positions = getRuntimeNodePositions(chart);
    expect(positions.find((node) => node.id === "rule:1")!.position).not.toEqual([300, 200]);
    const viewport = getGraphViewport(chart);
    chart.dispatchAction({ type: "select", seriesId: SERIES_ID, dataType: "node", dataIndex: 1 });
    chart.dispatchAction({
      type: "highlight",
      seriesId: SERIES_ID,
      dataType: "node",
      dataIndex: 1,
    });
    chart.dispatchAction({ type: "downplay", seriesId: SERIES_ID, dataType: "node", dataIndex: 1 });
    expect(getRuntimeNodePositions(chart)).toEqual(positions);
    expect(getGraphViewport(chart)).toEqual(viewport);
    expect(focusGraphNode(chart, "rule:1")).toBe(true);
    const current = getRuntimeNodePositions(chart).find((node) => node.id === "rule:1")!;
    const [x, y] = chart.convertToPixel({ seriesId: SERIES_ID }, current.position);
    expect(Math.abs(x - 400)).toBeLessThan(2);
    expect(Math.abs(y - 300)).toBeLessThan(2);
  });

  it("전체 맞춤에서 노드 아래 라벨이 잘리거나 하단 조작 영역에 겹치지 않는다", () => {
    const chart = createGraph();
    chart.setOption({
      series: [
        {
          id: SERIES_ID,
          data: [
            { id: "term:1", name: "위쪽 용어", x: 0, y: 0 },
            { id: "rule:1", name: "중간 규칙", x: 0, y: 300 },
            { id: "term:2", name: "아래쪽 용어", x: 0, y: 600 },
          ],
          label: {
            show: true,
            position: "bottom",
            width: 132,
            fontSize: 20,
            lineHeight: 30,
            distance: 20,
          },
        },
      ],
    });
    expect(fitGraphViewport(chart)).toBe(true);
    chart.renderToSVGString();
    const labels = chart
      .getZr()
      .storage.getDisplayList(true)
      .map((element) => element.getTextContent())
      .filter((label) => label?.style.text === "아래쪽 용어");
    expect(labels).toHaveLength(1);
    const label = labels[0]!;
    const bounds = label.getBoundingRect().clone();
    bounds.applyTransform(label.getComputedTransform()!);
    expect(bounds.y).toBeGreaterThan(0);
    expect(bounds.y + bounds.height).toBeLessThan(530);
  });

  it("없는 객체나 유효하지 않은 확대 입력은 현재 화면을 바꾸지 않는다", () => {
    const chart = createGraph();
    const viewport = getGraphViewport(chart);
    expect(focusGraphNode(chart, "rule:999")).toBe(false);
    zoomGraphViewport(chart, Number.NaN);
    zoomGraphViewport(chart, -1);
    expect(getGraphViewport(chart)).toEqual(viewport);
  });
});

interface GraphData {
  count: () => number;
  getId: (index: number) => string;
  setItemLayout: (index: number, point: [number, number]) => void;
  getItemGraphicEl: (index: number) => {
    ignore: boolean;
    transformCoordToGlobal: (x: number, y: number) => number[];
  };
}

interface GraphModel {
  getData: () => GraphData;
  getEdgeData: () => GraphData;
  getSelectedDataIndices: () => number[];
  forceLayout: { step: () => void };
}

function graphModel(chart: ECharts) {
  return (
    chart as unknown as { getModel: () => { getSeriesByIndex: (index: number) => GraphModel } }
  )
    .getModel()
    .getSeriesByIndex(0);
}

function visibleEdgeIds(chart: ECharts) {
  const data = graphModel(chart).getEdgeData();
  return Array.from({ length: data.count() }, (_, index) => index)
    .filter((index) => !data.getItemGraphicEl(index).ignore)
    .map((index) => data.getId(index));
}

function createVisibilityGraph(layout: "none" | "force" = "none") {
  const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  charts.push(chart);
  chart.setOption({
    animation: false,
    series: [
      {
        id: SERIES_ID,
        type: "graph",
        layout,
        roam: true,
        selectedMode: "single",
        symbolSize: 32,
        label: { show: true },
        categories: RELATION_KINDS.map((name) => ({ name })),
        force: { layoutAnimation: false, repulsion: 150, edgeLength: 160 },
        data: RELATION_KINDS.map((kind, index) => ({
          id: `${kind}:1`,
          name: `${kind} label`,
          category: kind,
          x: (index % 2) * 300,
          y: Math.floor(index / 2) * 200,
          fixed: layout === "force",
        })),
        links: [
          { id: "domain-term", source: "domain:1", target: "term:1" },
          { id: "domain-rule", source: "domain:1", target: "rule:1" },
          { id: "term-expression", source: "term:1", target: "expression:1" },
          { id: "term-rule", source: "term:1", target: "rule:1" },
        ],
      },
    ],
  });
  return chart;
}

describe("관계 유형 노출", () => {
  it("테마나 크기로 그래픽 요소가 갱신되어도 숨긴 유형과 간선을 다시 표시하지 않는다", () => {
    const chart = createVisibilityGraph();
    setGraphVisibleKinds(chart, ["term", "expression"]);
    chart.setOption({ series: [{ id: SERIES_ID, itemStyle: { borderWidth: 3 } }] });
    chart.resize({ width: 1000, height: 640 });
    expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual([
      "term:1",
      "expression:1",
    ]);
    expect(visibleEdgeIds(chart)).toEqual(["term-expression"]);
    const svg = chart.renderToSVGString();
    expect(svg).not.toContain("domain label");
    expect(svg).not.toContain("rule label");
  });

  it("숨긴 유형과 연결된 간선만 제외하고 원본 데이터·선택 인덱스·확대 상태를 유지한다", () => {
    const chart = createVisibilityGraph();
    focusGraphNode(chart, "term:1");
    zoomGraphViewport(chart, 1.5);
    const viewport = getGraphViewport(chart);
    const original = (chart.getOption().series as { data: unknown; links: unknown }[])[0];

    setGraphVisibleKinds(chart, ["term", "expression"]);

    expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual([
      "term:1",
      "expression:1",
    ]);
    const model = graphModel(chart);
    expect(visibleEdgeIds(chart)).toEqual(["term-expression"]);
    expect(chart.getOption().series).toMatchObject([
      { data: original.data, links: original.links },
    ]);
    expect(getGraphViewport(chart)).toEqual(viewport);
    expect(focusGraphNode(chart, "domain:1")).toBe(false);
    const svg = chart.renderToSVGString();
    expect(svg).toContain("term label");
    expect(svg).toContain("expression label");
    expect(svg).not.toContain("domain label");
    expect(svg).not.toContain("rule label");

    // 표현은 화면에서 두 번째여도 원본 세 번째 인덱스로 선택해야 한다.
    chart.dispatchAction({ type: "select", seriesId: SERIES_ID, dataType: "node", dataIndex: 2 });
    expect(model.getSelectedDataIndices()).toEqual([2]);
    expect(getGraphViewport(chart)).toEqual(viewport);
  });

  it.each(["none", "force"] as const)(
    "%s 배치에서 모두 숨긴 뒤 복원해도 노드·간선·좌표가 정상이다",
    (layout) => {
      const chart = createVisibilityGraph(layout);
      focusGraphNode(chart, "expression:1");
      const viewport = getGraphViewport(chart);

      setGraphVisibleKinds(chart, []);
      expect(getRuntimeNodePositions(chart)).toEqual([]);
      expect(visibleEdgeIds(chart)).toEqual([]);
      expect(fitGraphViewport(chart)).toBe(false);
      expect(chart.renderToSVGString()).not.toMatch(/NaN|Infinity/);
      expect(getGraphViewport(chart)).toEqual(viewport);

      setGraphVisibleKinds(chart, RELATION_KINDS);
      expect(getRuntimeNodePositions(chart)).toHaveLength(4);
      expect(visibleEdgeIds(chart)).toHaveLength(4);
      expect(chart.renderToSVGString()).not.toMatch(/NaN|Infinity/);
      expect(getGraphViewport(chart)).toEqual(viewport);
    },
  );

  it("force에서 이동한 노드를 숨겼다 복원해도 입력 좌표로 되돌아가지 않는다", () => {
    const chart = createVisibilityGraph("force");
    const model = graphModel(chart);
    model.getData().setItemLayout(0, [900, 900]);
    model.forceLayout.step();
    const positions = getRuntimeNodePositions(chart);
    expect(positions[0]).toEqual({ id: "domain:1", position: [900, 900] });

    setGraphVisibleKinds(chart, ["term", "expression", "rule"]);
    setGraphVisibleKinds(chart, RELATION_KINDS);

    expect(getRuntimeNodePositions(chart)).toEqual(positions);
  });

  it("한 유형만 남겨도 원본 좌표계를 유지해 화면 배율과 노드의 픽셀 위치를 바꾸지 않는다", () => {
    const chart = createVisibilityGraph();
    focusGraphNode(chart, "term:1");
    zoomGraphViewport(chart, 1.5);
    const positions = getRuntimeNodePositions(chart);
    const before = positions.map(({ position }) =>
      chart.convertToPixel({ seriesId: SERIES_ID }, position),
    );

    // 필터 후 하나의 노드만으로 좌표계를 다시 계산하면 이 위치와 배율이 달라진다.
    setGraphVisibleKinds(chart, ["expression"]);
    expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual(["expression:1"]);
    const after = positions.map(({ position }) =>
      chart.convertToPixel({ seriesId: SERIES_ID }, position),
    );
    expect(after).toEqual(before);
    setGraphVisibleKinds(chart, RELATION_KINDS);
    expect(
      positions.map(({ position }) => chart.convertToPixel({ seriesId: SERIES_ID }, position)),
    ).toEqual(before);
  });

  it("동일한 노출 설정을 다시 적용할 때 force 배치를 재계산하지 않는다", () => {
    const chart = createVisibilityGraph("force");
    const update = vi.spyOn(chart, "setOption");
    setGraphVisibleKinds(chart, RELATION_KINDS);
    expect(update).not.toHaveBeenCalled();

    setGraphVisibleKinds(chart, ["term", "rule"]);
    update.mockClear();
    const positions = getRuntimeNodePositions(chart);
    setGraphVisibleKinds(chart, ["rule", "term"]);
    expect(update).not.toHaveBeenCalled();
    expect(getRuntimeNodePositions(chart)).toEqual(positions);
  });
});
