import { init, type ECharts } from "echarts";
import { afterEach, expect, it } from "vitest";
import {
  getGraphViewport,
  getRuntimeNodePositions,
  setGraphVisibleKinds,
} from "@/lib/charts/graph-runtime";
import type { AnalysisGraph } from "../data/types";
import { graphOption } from "./options";
import { relationGroupNodeId } from "./relation-group-layout";
import { highlightMeaningSelection } from "./selection";
import { semanticCategories } from "./semantic-visibility";
import { fitSemanticGraph } from "./viewport";

const charts: ECharts[] = [];
afterEach(() => charts.splice(0).forEach((chart) => chart.dispose()));

interface Graphic {
  ignore: boolean;
  getTextContent(): Graphic;
}
interface GraphRuntime {
  getModel(): {
    getSeriesByIndex(index: number): {
      getData(): { getItemGraphicEl(index: number): Graphic };
      getEdgeData(): {
        count(): number;
        getItemGraphicEl(index: number): Graphic;
        getRawDataItem(index: number): {
          id: string;
          source: string;
          target: string;
          symbol?: string[];
        };
      };
    };
  };
}
const documentNode = { id: "a", label: "문서 A", kind: "document" } as const;

it("reveals only the hovered or selected relation in a dense graph while keeping its layout", () => {
  const items = Array.from({ length: 14 }, (_, index) => ({
    id: `item:${index}`,
    label: `항목 ${index}`,
    kind: "item" as const,
    itemType: "entity",
  }));
  const sample: AnalysisGraph = {
    nodes: [documentNode, ...items],
    edges: [
      ...items.slice(1).map((node, index) => ({
        id: `relation:${index}`,
        source: items[0].id,
        target: node.id,
        label: `관계 ${index}`,
        kind: "meaning" as const,
        directed: true,
      })),
      {
        id: "contains",
        source: documentNode.id,
        target: items[0].id,
        label: "문서 포함",
        kind: "contains",
        directed: false,
      },
    ],
  };
  const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  charts.push(chart);
  chart.setOption(graphOption(sample, items[0].id, false, true));
  fitSemanticGraph(chart, items[0].id);
  chart.renderToSVGString();
  const edges = (chart as unknown as GraphRuntime).getModel().getSeriesByIndex(0).getEdgeData();
  const nodes = (chart as unknown as GraphRuntime).getModel().getSeriesByIndex(0).getData();
  const viewport = getGraphViewport(chart),
    positions = getRuntimeNodePositions(chart);
  const visibleLabels = () => {
    // ECharts applies pending emphasis states on its animation frame, even with SSR.
    chart.getZr().animation.update();
    chart.renderToSVGString();
    return Array.from({ length: edges.count() }, (_, index) => index).filter((index) => {
      const edge = edges.getItemGraphicEl(index);
      return !edge.ignore && edge.getTextContent()?.ignore === false;
    });
  };
  expect(visibleLabels()).toEqual([]);
  chart.getZr().trigger("mouseover", { target: nodes.getItemGraphicEl(1) });
  expect(visibleLabels()).toEqual([]);
  chart.getZr().trigger("mouseout", { target: nodes.getItemGraphicEl(1) });
  chart.getZr().trigger("mouseover", { target: edges.getItemGraphicEl(0) });
  expect(visibleLabels()).toEqual([0]);
  chart.getZr().trigger("mouseout", { target: edges.getItemGraphicEl(0) });
  expect(visibleLabels()).toEqual([]);
  highlightMeaningSelection(chart, null, sample.edges[1].id);
  expect(visibleLabels()).toEqual([1]);
  highlightMeaningSelection(chart, items[0].id, null);
  expect(visibleLabels()).toEqual([]);
  highlightMeaningSelection(chart, null, null);
  expect(visibleLabels()).toEqual([]);
  chart.getZr().trigger("mouseover", { target: edges.getItemGraphicEl(sample.edges.length - 1) });
  expect(visibleLabels()).toEqual([]);
  chart.getZr().trigger("mouseout", { target: edges.getItemGraphicEl(sample.edges.length - 1) });
  expect(getGraphViewport(chart)).toEqual(viewport);
  expect(getRuntimeNodePositions(chart)).toEqual(positions);
});

it("limits default group labels and reveals an omitted label or an opened member on hover", () => {
  const groups = Array.from({ length: 5 }, (_, index) => ({
    id: `group:${index}`,
    label: "지지",
    predicate: "supports",
    anchorId: `anchor:${index}`,
    incoming: false,
    nodeIds: Array.from({ length: 4 }, (_, member) => `member:${index}:${member}`),
    edgeIds: Array.from({ length: 4 }, (_, member) => `edge:${index}:${member}`),
  }));
  const sample: AnalysisGraph = {
    nodes: groups.flatMap((group) =>
      [group.anchorId, ...group.nodeIds].map((id) => ({
        id,
        label: id,
        kind: "item" as const,
        itemType: "claim",
      })),
    ),
    relationGroups: groups,
    edges: groups.flatMap((group) =>
      group.nodeIds.map((id, index) => ({
        id: group.edgeIds[index],
        source: group.anchorId,
        target: id,
        label: group.label,
        kind: "meaning" as const,
        directed: true,
      })),
    ),
  };
  const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
  charts.push(chart);
  chart.setOption(graphOption(sample, null, false, true));
  setGraphVisibleKinds(chart, semanticCategories(sample, [], false));
  const edges = (chart as unknown as GraphRuntime).getModel().getSeriesByIndex(0).getEdgeData();
  const indexOf = (id: string) =>
    Array.from({ length: edges.count() }, (_, index) => index).find(
      (index) => edges.getRawDataItem(index).id === id,
    )!;
  const visibleLabels = () => {
    chart.getZr().animation.update();
    chart.renderToSVGString();
    return Array.from({ length: edges.count() }, (_, index) => index).filter((index) => {
      const edge = edges.getItemGraphicEl(index);
      return !edge.ignore && edge.getTextContent()?.ignore === false;
    });
  };
  const aggregates = groups.map((group) => indexOf(`aggregate:${group.id}`));
  expect(visibleLabels()).toEqual(aggregates.slice(0, 4));
  const last = edges.getItemGraphicEl(aggregates[4]);
  chart.getZr().trigger("mouseover", { target: last });
  expect(visibleLabels()).toContain(aggregates[4]);
  chart.getZr().trigger("mouseout", { target: last });
  expect(visibleLabels()).not.toContain(aggregates[4]);
  setGraphVisibleKinds(chart, semanticCategories(sample, [], false, new Set([groups[0].id])));
  expect(visibleLabels()).toEqual(aggregates.slice(1, 4));
  const member = indexOf(groups[0].edgeIds[0]);
  chart.getZr().trigger("mouseover", { target: edges.getItemGraphicEl(member) });
  expect(visibleLabels()).toContain(member);
  expect(edges.getItemGraphicEl(aggregates[0]).ignore).toBe(true);
  chart.getZr().trigger("mouseout", { target: edges.getItemGraphicEl(member) });
  expect(visibleLabels()).not.toContain(member);
});

it.each([false, true])(
  "preserves relation direction when an incoming=%s group is summarized and reopened",
  (incoming) => {
    const members = Array.from({ length: 8 }, (_, index) => `member:${index}`);
    const group = {
      id: "support",
      label: "지지",
      predicate: "supports",
      anchorId: "anchor",
      incoming,
      nodeIds: members,
      edgeIds: members.map((id) => `edge:${id}`),
    };
    const sample: AnalysisGraph = {
      nodes: ["anchor", ...members].map((id) => ({
        id,
        label: id,
        kind: "item",
        itemType: "evidence",
      })),
      relationGroups: [group],
      edges: members.map((id, index) => ({
        id: group.edgeIds[index],
        source: incoming ? id : "anchor",
        target: incoming ? "anchor" : id,
        kind: "meaning",
        label: "지지",
        directed: true,
      })),
    };
    const chart = init(null, undefined, { renderer: "svg", ssr: true, width: 800, height: 600 });
    charts.push(chart);
    chart.setOption(graphOption(sample, "anchor", false, true));
    setGraphVisibleKinds(chart, semanticCategories(sample, [], false));
    chart.renderToSVGString();
    const edges = (chart as unknown as GraphRuntime).getModel().getSeriesByIndex(0).getEdgeData();
    const index = Array.from({ length: edges.count() }, (_, i) => i).find(
      (i) => edges.getRawDataItem(i).id === "aggregate:support",
    )!;
    const aggregate = edges.getRawDataItem(index);
    expect(aggregate.source).toBe(incoming ? relationGroupNodeId(group.id) : "anchor");
    expect(aggregate.target).toBe(incoming ? "anchor" : relationGroupNodeId(group.id));
    expect(aggregate.symbol).toEqual(["none", "arrow"]);
    expect(edges.getItemGraphicEl(index).ignore).toBe(false);
    for (let i = 0; i < members.length; i++) expect(edges.getItemGraphicEl(i).ignore).toBe(true);
    setGraphVisibleKinds(chart, semanticCategories(sample, [], false, new Set([group.id])));
    expect(edges.getItemGraphicEl(index).ignore).toBe(true);
    for (let i = 0; i < members.length; i++) {
      expect(edges.getItemGraphicEl(i).ignore).toBe(false);
      expect(edges.getRawDataItem(i).source).toBe(sample.edges[i].source);
      expect(edges.getRawDataItem(i).target).toBe(sample.edges[i].target);
    }
  },
);
