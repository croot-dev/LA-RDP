import type { EChartsOption, GraphSeriesOption, TooltipComponentOption } from "echarts";

import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";
import { MAX_GRAPH_ZOOM, MIN_GRAPH_ZOOM, SERIES_ID } from "@/lib/charts/graph-runtime";
import { GRAPH_PALETTE, graphNodeTheme, graphTheme, graphTooltip } from "@/lib/charts/graph-theme";

import { createRelationGraphLayout } from "./relation-graph-layout";

export const RELATION_GRAPH_HEIGHT = 640;

export const RELATION_NODE_STYLE = {
  domain: { label: "도메인", ...GRAPH_PALETTE.amber },
  term: { label: "표준용어", ...GRAPH_PALETTE.indigo },
  expression: { label: "표현", ...GRAPH_PALETTE.cyan },
  rule: { label: "규칙", ...GRAPH_PALETTE.pink },
} satisfies Record<RelationNode["kind"], Record<string, string>>;

type GraphNode = Extract<NonNullable<GraphSeriesOption["data"]>[number], { id?: string }> & {
  tooltip?: TooltipComponentOption;
  emphasis?: GraphSeriesOption["emphasis"];
};
interface GraphView {
  width: number;
  height?: number;
  reducedMotion?: boolean;
  dark?: boolean;
}

/** 선택·hover는 ECharts 상태로 처리하여 노드 데이터와 force 배치를 다시 만들지 않는다. */
export function createRelationGraphOption(
  nodes: readonly RelationNode[],
  edges: readonly RelationEdge[],
  view: GraphView,
  layout = createRelationGraphLayout(nodes, edges, view.reducedMotion),
): EChartsOption & { series: [GraphSeriesOption] } {
  const nodesById = new Map(nodes.map((node) => [node.id, node]));
  const { positions, adjacent, edges: visibleEdges } = layout;
  const height = view.height ?? RELATION_GRAPH_HEIGHT;
  const points = [...positions.values()];
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const rangeX = points.length > 1 ? Math.max(...xs) - Math.min(...xs) || 2 : 2;
  const rangeY = points.length > 1 ? Math.max(...ys) - Math.min(...ys) || 2 : 2;
  const fit = Math.min(Math.max(1, view.width - 112) / rangeX, Math.max(1, height - 112) / rangeY);
  const dark = view.dark ?? false;
  const theme = graphTheme(dark);
  const data: GraphNode[] = nodes.map((node) => {
    const palette = RELATION_NODE_STYLE[node.kind];
    const appearance = graphNodeTheme(palette, theme);
    const degree = adjacent.get(node.id)!.size;
    const description = Array.from((node.description ?? "").replace(/\s+/g, " ").trim());
    const descriptionTruncated = description.length > 140;
    const descriptionPreview =
      description.slice(0, 140).join("") + (descriptionTruncated ? "…" : "");
    return {
      id: node.id,
      name: node.label,
      category: node.kind,
      value: degree,
      ...positions.get(node.id),
      symbol: "circle",
      symbolSize: Math.min(55, (degree ? 23 : 20) + Math.log2(degree + 1) * 7) * 0.75,
      cursor: "pointer",
      ...appearance,
      itemStyle: { ...appearance.itemStyle, borderWidth: 1 },
      emphasis: {
        ...appearance.emphasis,
        itemStyle: { ...appearance.emphasis.itemStyle, borderWidth: 1.5 },
      },
      select: {
        ...appearance.select,
        itemStyle: { ...appearance.select.itemStyle, borderWidth: 2 },
      },
      label: {
        ...appearance.label,
        show:
          nodes.length <= 60 ||
          degree >= 3 ||
          (degree > 0 && (node.kind === "domain" || node.kind === "term")),
        formatter: () => node.label.replace(/[\r\n]+/g, " "),
      },
      tooltip: {
        formatter: () =>
          graphTooltip(
            node.label,
            [
              ["구분", palette.label],
              ["도메인", node.domain_cd],
              ["설명", descriptionPreview],
              ["조회 연결", `${degree}개`],
            ],
            descriptionTruncated ? "선택하면 전체 설명을 볼 수 있습니다." : undefined,
          ),
      },
    };
  });

  return {
    backgroundColor: "transparent",
    animation: !view.reducedMotion,
    animationDuration: 480,
    animationDurationUpdate: 240,
    animationEasingUpdate: "cubicOut",
    tooltip: theme.tooltip,
    aria: {
      enabled: true,
      description: `${nodes.length}개 항목과 ${visibleEdges.length}개 연결로 이루어진 거버넌스 관계도`,
    },
    series: [
      {
        id: SERIES_ID,
        type: "graph",
        categories: Object.keys(RELATION_NODE_STYLE).map((kind) => ({ name: kind })),
        layout: view.reducedMotion || nodes.length < 3 ? "none" : "force",
        left: "center",
        top: "middle",
        // 데이터 범위의 종횡비를 유지해야 SVG 원이 타원으로 변하지 않는다.
        width: rangeX * fit,
        height: rangeY * fit,
        roam: true,
        draggable: true,
        selectedMode: "single",
        scaleLimit: { min: MIN_GRAPH_ZOOM, max: MAX_GRAPH_ZOOM },
        force: {
          initLayout: "none",
          repulsion: [160, Math.min(900, 280 + nodes.length * 3)],
          edgeLength: [72, 105 + Math.sqrt(nodes.length) * 6],
          gravity: nodes.length > 80 ? 0.07 : 0.045,
          friction: 0.18,
          layoutAnimation: !view.reducedMotion,
        },
        data,
        labelLayout: { hideOverlap: true },
        links: visibleEdges.map((edge) => ({
          id: edge.id,
          source: edge.source,
          target: edge.target,
          lineStyle: theme.line,
          label: { show: false, formatter: () => edge.label },
          emphasis: {
            lineStyle: {
              width: 2.2,
              opacity: 1,
              color: RELATION_NODE_STYLE[nodesById.get(edge.source)!.kind].color,
            },
            label: { show: false },
          },
          select: { lineStyle: { width: 2, opacity: 1 }, label: { show: false } },
          tooltip: {
            formatter: () =>
              graphTooltip(edge.label, [
                ["시작", nodesById.get(edge.source)!.label],
                ["대상", nodesById.get(edge.target)!.label],
              ]),
          },
        })),
        edgeSymbol: ["none", "arrow"],
        edgeSymbolSize: [0, 4],
        edgeLabel: {
          color: theme.text,
          fontSize: 11,
          backgroundColor: theme.surface,
          borderRadius: 2,
          padding: [3, 6],
        },
        emphasis: { focus: "adjacency", scale: 1.22 },
        blur: theme.blur,
      },
    ],
  };
}
