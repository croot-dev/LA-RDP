import { init, type ECharts } from "echarts";
import { afterEach, expect, it } from "vitest";
import {
  fitGraphViewport,
  getGraphViewport,
  getRuntimeNodePositions,
  setGraphVisibleKinds,
  zoomGraphViewport,
} from "@/lib/charts/graph-runtime";
import type { AnalysisGraph, RelationGroup } from "../data/types";
import { graphOption } from "./options";
import { isRelationGroupNode, relationGroupNodeId } from "./relation-group-layout";
import { detailLevel, semanticCategories } from "./semantic-visibility";

const charts: ECharts[] = [];
afterEach(() => charts.splice(0).forEach((chart) => chart.dispose()));

function sample(): AnalysisGraph {
  const groups: RelationGroup[] = ["supports", "refutes"].map((predicate) => ({
    id: predicate,
    label: predicate === "supports" ? "지지" : "반박",
    anchorId: "item:anchor",
    predicate,
    incoming: true,
    nodeIds: Array.from({ length: 24 }, (_, i) => `item:${predicate}-${i}`),
    edgeIds: Array.from({ length: 24 }, (_, i) => `${predicate}:${i}`),
  }));
  return {
    nodes: [
      { id: "document", label: "문서", kind: "document" },
      { id: "item:anchor", label: "주장", kind: "item", itemType: "claim" },
      ...groups.flatMap((group) =>
        group.nodeIds.map((id, index) => ({
          id,
          label: id,
          kind: "item" as const,
          itemType: index % 2 ? "evidence" : "term",
        })),
      ),
    ],
    relationGroups: groups,
    edges: groups.flatMap((group) =>
      group.nodeIds.map((id, index) => ({
        id: group.edgeIds[index],
        source: id,
        target: group.anchorId,
        kind: "meaning" as const,
        label: group.label,
        directed: true,
        predicate: group.predicate,
      })),
    ),
  };
}
function createChart(graph: AnalysisGraph) {
  const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 900, height: 700 });
  charts.push(chart);
  chart.setOption(graphOption(graph, "document", false, true));
  return chart;
}
it("reveals connection-group members on zoom without changing their native force positions", () => {
  const graph = sample(),
    chart = createChart(graph);
  const allPositions = getRuntimeNodePositions(chart);
  setGraphVisibleKinds(chart, semanticCategories(graph, [], false));
  const collapsedIds = [
    "document",
    "item:anchor",
    ...graph.relationGroups!.map((group) => relationGroupNodeId(group.id)),
  ];
  expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual(collapsedIds);
  fitGraphViewport(chart, "document");
  const base = getGraphViewport(chart)!.zoom;
  zoomGraphViewport(chart, 1.6);
  expect(detailLevel(getGraphViewport(chart)!.zoom / base, false)).toBe(true);
  setGraphVisibleKinds(chart, semanticCategories(graph, [], true));
  expect(getRuntimeNodePositions(chart)).toEqual(
    allPositions.filter((node) => !isRelationGroupNode(node.id)),
  );
  zoomGraphViewport(chart, 1 / 1.6);
  expect(detailLevel(getGraphViewport(chart)!.zoom / base, true)).toBe(false);
  setGraphVisibleKinds(chart, semanticCategories(graph, [], false));
  expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual(collapsedIds);
});
it("opens only the selected connection group while leaving the other relation summarized", () => {
  const graph = sample(),
    chart = createChart(graph);
  setGraphVisibleKinds(chart, semanticCategories(graph, [], false, new Set(["supports"])));
  const expected = [
    "document",
    "item:anchor",
    ...graph.relationGroups![0].nodeIds,
    relationGroupNodeId("refutes"),
  ];
  expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual(expected);
  chart.resize({ width: 650, height: 700 });
  expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual(expected);
});
it("filters mixed-type group members and keeps the explicit center visible", () => {
  const graph = sample();
  graph.exploration = {
    mode: "item",
    depth: 1,
    itemId: "anchor",
    type: null,
    query: "",
    documentTotal: 49,
    total: 48,
    shown: 48,
    canExpand: false,
    unconnected: 0,
  };
  const chart = createChart(graph);
  setGraphVisibleKinds(chart, semanticCategories(graph, ["claim", "term"], true));
  expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual(
    graph.nodes.filter((node) => node.itemType !== "term").map((node) => node.id),
  );
  setGraphVisibleKinds(chart, semanticCategories(graph, ["claim", "term", "evidence"], false));
  expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual([
    "document",
    "item:anchor",
  ]);
});
it("keeps sparse relationships visible regardless of type counts and avoids zoom-boundary flicker", () => {
  const graph = sample();
  delete graph.relationGroups;
  const chart = createChart(graph);
  setGraphVisibleKinds(chart, semanticCategories(graph, [], false));
  expect(getRuntimeNodePositions(chart).map((node) => node.id)).toEqual(
    graph.nodes.map((node) => node.id),
  );
  expect(detailLevel(1.4, false)).toBe(false);
  expect(detailLevel(1.4, true)).toBe(true);
  expect(detailLevel(1.15, true)).toBe(false);
  expect(detailLevel(1.45, false)).toBe(true);
});
