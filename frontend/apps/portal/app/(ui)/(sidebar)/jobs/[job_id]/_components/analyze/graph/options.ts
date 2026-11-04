import type { EChartsOption, GraphSeriesOption } from "echarts";
import { MAX_GRAPH_ZOOM, MIN_GRAPH_ZOOM, SERIES_ID } from "@/lib/charts/graph-runtime";
import { GRAPH_PALETTE, graphNodeTheme, graphTheme, graphTooltip } from "@/lib/charts/graph-theme";
import { NODE_LABEL_LIMIT } from "../data/limits";
import { itemTypeColor, itemTypeLabel, type AnalysisGraph, type GraphEdge } from "../data/types";
import {
  RELATION_GROUP_COLOR,
  relationGroupLayout,
  relationGroupNodeId,
  visibleRelationGroups,
} from "./relation-group-layout";
import { clusterCategory, meaningNodeCategory } from "./semantic-visibility";

/**
 * 라벨 없이 옅은 선으로만 표시하는 관계.
 *
 * @remarks
 * 관계 대부분이 `about`이라 그 라벨은 정보가 되지 못하고 드문 관계의 라벨을 가리기 때문.
 * 관계 이름은 툴팁과 관계 상세에서 확인.
 */
const AMBIENT_PREDICATES = new Set(["about"]);
const labeledEdge = (edge: GraphEdge) =>
  edge.kind !== "contains" && Boolean(edge.label) && !AMBIENT_PREDICATES.has(edge.predicate ?? "");

export function graphOption(
  graph: AnalysisGraph,
  focusedId: string | null,
  dark: boolean,
  reducedMotion: boolean,
  pinned: ReadonlySet<string> = new Set(),
  coordinates: ReadonlyMap<string, { x: number; y: number }> = new Map(),
): EChartsOption {
  const theme = graphTheme(dark);
  const others = graph.nodes.filter((node) => node.id !== focusedId);
  const initialPositions = new Map(
    graph.nodes.map((node) => {
      const angle =
        (2 * Math.PI * others.findIndex((other) => other.id === node.id)) /
        Math.max(1, others.length);
      return [
        node.id,
        coordinates.get(node.id) ??
          (node.id === focusedId
            ? { x: 0, y: 0 }
            : { x: Math.cos(angle) * 170, y: Math.sin(angle) * 170 }),
      ] as const;
    }),
  );
  const groups = relationGroupLayout(
    visibleRelationGroups(graph.relationGroups ?? []),
    initialPositions,
  );
  const groupedPositions = new Map(
    groups.flatMap((group) => group.positions.map((point) => [point.id, point] as const)),
  );
  const groupedEdges = new Set(groups.flatMap(({ group }) => group.edgeIds));
  // 첫 화면의 기준값. 확대 후에는 실제 화면 여백과 겹침을 보고 런타임에서 추가 표시한다.
  const showIndividualLabels = graph.edges.filter(labeledEdge).length <= 8;
  const nodesById = new Map(graph.nodes.map((node) => [node.id, node]));
  const labelCount = Math.min(12, others.length);
  const labeledItems = new Set([
    ...groups.flatMap(({ group }) => [group.anchorId, ...group.nodeIds.slice(0, 2)]),
    ...Array.from(
      { length: labelCount },
      (_, index) => others[Math.floor((index * others.length) / labelCount)].id,
    ),
  ]);
  const series: GraphSeriesOption = {
    id: SERIES_ID,
    type: "graph",
    categories: [
      ...[
        ...new Set([
          "document",
          "focus",
          ...graph.nodes.map((node) => meaningNodeCategory(graph, node)),
        ]),
      ].map((name) => ({ name })),
      ...groups.map(({ group }) => ({ name: clusterCategory(group.id) })),
    ],
    layout: "force",
    roam: true,
    draggable: true,
    selectedMode: "single",
    scaleLimit: { min: MIN_GRAPH_ZOOM, max: MAX_GRAPH_ZOOM },
    nodeScaleRatio: 0 as GraphSeriesOption["nodeScaleRatio"],
    force: {
      initLayout: "none",
      repulsion: groups.length ? 120 : 220,
      edgeLength: groups.length ? [45, 125] : [65, 115],
      gravity: groups.length ? 0.04 : 0.1,
      friction: 0.2,
      layoutAnimation: !reducedMotion,
    },
    animation: !reducedMotion,
    animationDurationUpdate: reducedMotion ? 0 : 240,
    // labelLayout은 edge 라벨 좌표까지 변환하므로 사용하지 않는다.
    edgeLabel: {
      position: "insideMiddle",
      distance: 0,
      show: false,
      fontSize: 11,
      fontWeight: 500,
      color: theme.activeText,
      backgroundColor: theme.surface,
      padding: [1, 3],
      borderRadius: 3,
      formatter: (params) => String((params.data as { name?: string }).name ?? ""),
    },
    lineStyle: theme.line,
    emphasis: { focus: "adjacency", scale: 1.12 },
    blur: theme.blur,
    data: [
      ...graph.nodes.map((node) => {
        const focused = node.id === focusedId;
        const color = itemTypeColor(node.itemType ?? "");
        const palette = node.kind === "document" ? GRAPH_PALETTE.pink : { color, border: color };
        const appearance = graphNodeTheme(palette, theme, true);
        const position =
          coordinates.get(node.id) ??
          groupedPositions.get(node.id) ??
          initialPositions.get(node.id)!;
        return {
          id: node.id,
          name: node.label,
          category: meaningNodeCategory(graph, node),
          x: position.x,
          y: position.y,
          fixed: focused || pinned.has(node.id),
          symbol: "circle",
          symbolSize: focused ? 30 : node.kind === "document" ? 24 : 18,
          cursor: "pointer",
          ...appearance,
          itemStyle: { ...appearance.itemStyle, ...(focused ? appearance.select.itemStyle : {}) },
          label: {
            ...appearance.label,
            show:
              focused ||
              node.kind === "document" ||
              graph.nodes.length <= NODE_LABEL_LIMIT ||
              labeledItems.has(node.id),
            width: focused ? 160 : 112,
            fontSize: 12,
            formatter: () => node.label.replace(/[\r\n]+/g, " "),
            fontWeight: focused ? 700 : 500,
            color: focused ? theme.activeText : theme.text,
          },
          tooltip: {
            formatter: () =>
              graphTooltip(node.label, [
                [
                  "구분",
                  node.kind === "document"
                    ? "문서"
                    : node.itemType
                      ? itemTypeLabel(node.itemType)
                      : "의미 항목",
                ],
                ...(node.depth ? [["관계 거리", `${node.depth}단계`] as [string, string]] : []),
              ]),
          },
        };
      }),
      ...groups.map(({ group, x, y }) => {
        const color = RELATION_GROUP_COLOR;
        const appearance = graphNodeTheme({ color, border: color }, theme, true);
        const id = relationGroupNodeId(group.id);
        return {
          id,
          name: group.label,
          x: coordinates.get(id)?.x ?? x,
          y: coordinates.get(id)?.y ?? y,
          fixed: pinned.has(id),
          draggable: true,
          category: clusterCategory(group.id),
          symbolSize: 34,
          cursor: "pointer",
          ...appearance,
          label: {
            ...appearance.label,
            show: true,
            width: 112,
            fontSize: 12,
            fontWeight: 600,
            formatter: () => `${group.nodeIds.length.toLocaleString()}개 항목`,
          },
          tooltip: {
            formatter: () =>
              graphTooltip(`${group.label} · ${group.nodeIds.length}개`, [
                ["연결 항목", nodesById.get(group.anchorId)?.label ?? null],
                ["방향", group.incoming ? "묶음 → 연결 항목" : "연결 항목 → 묶음"],
                ["탐색", "선택하면 연결 항목 표시"],
              ]),
          },
        };
      }),
    ],
    links: [
      ...graph.edges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        name: edge.label,
        value: 0,
        ignoreForceLayout: groupedEdges.has(edge.id),
        symbol: ["none", edge.directed ? "arrow" : "none"],
        symbolSize: 5,
        lineStyle: {
          ...theme.line,
          type: edge.kind === "contains" ? ("dashed" as const) : ("solid" as const),
          ...(labeledEdge(edge) ? { color: theme.text, opacity: 0.5 } : { width: 1, opacity: 0.5 }),
        },
        label: { show: showIndividualLabels && labeledEdge(edge) },
        emphasis: {
          label: {
            show: labeledEdge(edge),
            fontSize: 12,
            fontWeight: 600,
            padding: [2, 4],
          },
          lineStyle: { width: 2.2, opacity: 1 },
        },
        select: { lineStyle: { width: 2, opacity: 1 } },
        tooltip: {
          formatter: () =>
            graphTooltip(edge.label, [
              ["시작", nodesById.get(edge.source)?.label ?? null],
              ["대상", nodesById.get(edge.target)?.label ?? null],
            ]),
        },
      })),
      ...groups.flatMap(({ group }, index) => [
        {
          id: `aggregate:${group.id}`,
          source: group.incoming ? relationGroupNodeId(group.id) : group.anchorId,
          target: group.incoming ? group.anchorId : relationGroupNodeId(group.id),
          name: group.label,
          value: 0,
          symbol: ["none", "arrow"],
          symbolSize: 5,
          lineStyle: { ...theme.line, color: RELATION_GROUP_COLOR, width: 1.5, opacity: 0.9 },
          label: { show: index < 4 },
          emphasis: {
            label: { show: true, fontSize: 12, fontWeight: 600, padding: [2, 4] },
            lineStyle: { width: 2.2, opacity: 1 },
          },
          tooltip: {
            formatter: () =>
              graphTooltip(group.label, [
                ["연결 항목", nodesById.get(group.anchorId)?.label ?? null],
                ["묶인 항목", `${group.nodeIds.length}개`],
              ]),
          },
        },
        ...group.nodeIds.map((id) => ({
          id: `layout:${id}`,
          source: relationGroupNodeId(group.id),
          target: id,
          value: 1,
          lineStyle: { opacity: 0 },
          label: { show: false },
          tooltip: { show: false },
          emphasis: { disabled: true, lineStyle: { opacity: 0 } },
        })),
      ]),
    ],
  };
  return {
    animation: !reducedMotion,
    animationDuration: 480,
    animationDurationUpdate: 240,
    animationEasingUpdate: "cubicOut",
    backgroundColor: "transparent",
    tooltip: theme.tooltip,
    aria: { enabled: true },
    series: [series],
  };
}
