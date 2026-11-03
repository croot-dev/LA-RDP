import { init, type ECharts, type GraphSeriesOption } from "echarts";
import { afterEach, expect, it } from "vitest";
import {
  getGraphViewport,
  getRuntimeNodePositions,
  setGraphVisibleKinds,
  zoomGraphViewport,
} from "@/lib/charts/graph-runtime";
import type { AnalysisGraph, GraphEdge } from "../data/types";
import { updateEdgeLabels } from "./edge-labels";
import { graphOption } from "./options";
import { highlightMeaningSelection } from "./selection";
import { semanticCategories } from "./semantic-visibility";

interface Graphic {
  ignore: boolean;
  getTextContent(): Graphic | undefined;
  getBoundingRect(): { x: number; y: number; width: number; height: number };
  transformCoordToGlobal(x: number, y: number): number[];
}
interface Data {
  count(): number;
  getRawDataItem(index: number): { id: string };
  getItemGraphicEl(index: number): Graphic;
}
interface Runtime {
  getModel(): { getSeriesByIndex(index: number): { getData(): Data; getEdgeData(): Data } };
}
type Point = { x: number; y: number };
const charts: ECharts[] = [];
afterEach(() => charts.splice(0).forEach((chart) => chart.dispose()));

function setup(
  points: Record<string, Point>,
  links: [string, string, string][],
  extra: Partial<AnalysisGraph> = {},
) {
  const graph: AnalysisGraph = {
    nodes: Object.keys(points).map((id) => ({ id, label: id, kind: "item", itemType: "entity" })),
    edges: links.map(([id, source, target]): GraphEdge => ({
      id,
      source,
      target,
      label: "관련",
      kind: "meaning",
      directed: true,
    })),
    ...extra,
  };
  const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  charts.push(chart);
  const option = graphOption(graph, null, false, true, new Set(), new Map(Object.entries(points)));
  const series = (option.series as GraphSeriesOption[])[0];
  series.layout = "none";
  series.left = 0;
  series.top = 0;
  series.width = 800;
  series.height = 600;
  series.data = [
    ...(series.data ?? []),
    { id: "bounds:top", x: 0, y: 0, category: "bounds", label: { show: false } },
    { id: "bounds:bottom", x: 800, y: 600, category: "bounds", label: { show: false } },
  ];
  series.links = series.links?.map((edge) => ({
    ...edge,
    lineStyle: { ...edge.lineStyle, curveness: 0 },
  }));
  chart.setOption(option);
  setGraphVisibleKinds(chart, semanticCategories(graph, [], false));
  chart.renderToSVGString();
  const edges = (chart as unknown as Runtime).getModel().getSeriesByIndex(0).getEdgeData();
  const indexOf = (id: string) =>
    Array.from({ length: edges.count() }, (_, i) => i).find(
      (i) => edges.getRawDataItem(i).id === id,
    )!;
  const visible = (relativeZoom: number) => {
    chart.getZr().animation.update();
    chart.renderToSVGString();
    updateEdgeLabels(chart, relativeZoom);
    chart.renderToSVGString();
    return Array.from({ length: edges.count() }, (_, index) => index)
      .filter((index) => {
        const edge = edges.getItemGraphicEl(index);
        return !edge.ignore && edge.getTextContent()?.ignore === false;
      })
      .map((index) => edges.getRawDataItem(index).id);
  };
  return { chart, graph, edges, indexOf, visible };
}

function dense(points: Record<string, Point>, links: [string, string, string][]) {
  // Additional short relations exercise a dense graph without obscuring the geometry under test.
  const more = Math.max(0, 9 - links.length);
  for (let i = 0; i < more; i++) {
    points[`stub:${i}:a`] = { x: 30, y: 30 + i * 35 };
    points[`stub:${i}:b`] = { x: 34, y: 30 + i * 35 };
    links.push([`stub:${i}`, `stub:${i}:a`, `stub:${i}:b`]);
  }
  return setup(points, links);
}

function bounds(element: Graphic) {
  const r = element.getBoundingRect();
  const points = [
    [r.x, r.y],
    [r.x + r.width, r.y],
    [r.x, r.y + r.height],
    [r.x + r.width, r.y + r.height],
  ].map(([x, y]) => element.transformCoordToGlobal(x, y));
  return {
    left: Math.min(...points.map(([x]) => x)),
    right: Math.max(...points.map(([x]) => x)),
    top: Math.min(...points.map(([, y]) => y)),
    bottom: Math.max(...points.map(([, y]) => y)),
  };
}

it("reveals readable labels on zoom and hides them on zoom out without moving the graph", () => {
  const points: Record<string, Point> = {};
  const links: [string, string, string][] = [];
  for (let i = 0; i < 9; i++) {
    points[`a${i}`] = { x: 280, y: 200 + i * 25 };
    points[`b${i}`] = { x: 520, y: 200 + i * 25 };
    links.push([`edge:${i}`, `a${i}`, `b${i}`]);
  }
  const { chart, visible } = setup(points, links);
  expect(visible(1)).toEqual([]);
  zoomGraphViewport(chart, 1.2);
  expect(visible(1.2)).toEqual([]);
  zoomGraphViewport(chart, 2 / 1.2);
  const viewport = getGraphViewport(chart),
    coordinates = getRuntimeNodePositions(chart);
  const shown = visible(2);
  expect(shown.length).toBeGreaterThan(0);
  for (let frame = 0; frame < 5; frame++) expect(visible(2)).toEqual(shown);
  expect(getGraphViewport(chart)).toEqual(viewport);
  expect(getRuntimeNodePositions(chart)).toEqual(coordinates);
  zoomGraphViewport(chart, 1.2 / 2);
  expect(visible(1.2).length).toBeGreaterThan(0);
  zoomGraphViewport(chart, 1 / 1.2);
  expect(visible(1)).toEqual([]);
});

it("avoids overlapping edge and node labels, node symbols, short edges and offscreen labels", () => {
  const { chart, edges, indexOf, visible } = dense(
    {
      a: { x: 280, y: 260 },
      b: { x: 520, y: 260 },
      c: { x: 300, y: 260 },
      d: { x: 500, y: 260 },
      e: { x: 280, y: 340 },
      f: { x: 520, y: 340 },
      blocker: { x: 400, y: 340 },
      caption: { x: 400, y: 320 },
      g: { x: 280, y: 330 },
      h: { x: 520, y: 330 },
      shortA: { x: 390, y: 390 },
      shortB: { x: 400, y: 390 },
      offA: { x: 40, y: 300 },
      offB: { x: 120, y: 300 },
    },
    [
      ["long", "a", "b"],
      ["overlap", "c", "d"],
      ["blocked", "e", "f"],
      ["caption-blocked", "g", "h"],
      ["short", "shortA", "shortB"],
      ["offscreen", "offA", "offB"],
    ],
  );
  zoomGraphViewport(chart, 2);
  const shown = visible(2);
  expect(shown.filter((id) => id === "long" || id === "overlap")).toHaveLength(1);
  expect(shown).not.toContain("blocked");
  expect(shown).not.toContain("caption-blocked");
  expect(shown).not.toContain("short");
  expect(shown).not.toContain("offscreen");
  const boxes = shown.map((id) => bounds(edges.getItemGraphicEl(indexOf(id)).getTextContent()!));
  for (const [index, box] of boxes.entries()) {
    expect(box.left).toBeGreaterThanOrEqual(0);
    expect(box.right).toBeLessThanOrEqual(chart.getWidth());
    for (const other of boxes.slice(index + 1))
      expect(
        box.right <= other.left ||
          other.right <= box.left ||
          box.bottom <= other.top ||
          other.bottom <= box.top,
      ).toBe(true);
  }
});

it("prioritizes hover and selection while restoring automatic visibility after they end", () => {
  const { chart, edges, indexOf, visible } = dense(
    {
      a: { x: 280, y: 260 },
      b: { x: 520, y: 260 },
      c: { x: 300, y: 260 },
      d: { x: 500, y: 260 },
    },
    [
      ["long", "a", "b"],
      ["overlap", "c", "d"],
    ],
  );
  expect(visible(1)).toEqual([]);
  const target = edges.getItemGraphicEl(indexOf("overlap"));
  chart.getZr().trigger("mouseover", { target });
  expect(visible(1)).toContain("overlap");
  chart.getZr().trigger("mouseout", { target });
  expect(visible(1)).toEqual([]);
  zoomGraphViewport(chart, 2);
  expect(visible(2)).toContain("long");
  highlightMeaningSelection(chart, null, "overlap");
  expect(visible(2)).toContain("overlap");
  expect(visible(2)).not.toContain("long");
  zoomGraphViewport(chart, 0.5);
  expect(visible(1)).toContain("overlap");
  highlightMeaningSelection(chart, null, null);
  expect(visible(1)).toEqual([]);
});

it("never reveals hidden group members and recalculates when a group opens", () => {
  const members = ["n", "e", "s", "w"];
  const group = {
    id: "related",
    label: "관련",
    anchorId: "anchor",
    predicate: "about",
    incoming: false,
    nodeIds: members,
    edgeIds: members.map((id) => `edge:${id}`),
  };
  const points = {
    anchor: { x: 400, y: 300 },
    n: { x: 400, y: 180 },
    e: { x: 520, y: 300 },
    s: { x: 400, y: 420 },
    w: { x: 280, y: 300 },
  };
  const { chart, graph, visible } = setup(
    points,
    members.map((id) => [`edge:${id}`, "anchor", id]),
    { relationGroups: [group] },
  );
  zoomGraphViewport(chart, 1.5);
  expect(visible(1.5).some((id) => group.edgeIds.includes(id))).toBe(false);
  setGraphVisibleKinds(chart, semanticCategories(graph, [], false, new Set([group.id])));
  const shown = visible(1.5);
  expect(shown).not.toContain("aggregate:related");
  expect(shown.some((id) => group.edgeIds.includes(id))).toBe(true);
});
