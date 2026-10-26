import type { EChartsOption, GraphSeriesOption, TooltipComponentOption } from "echarts";

import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";
import { escapeHtml } from "@/lib/utils";

import { createRelationGraphLayout } from "./relation-graph-layout";

export const RELATION_GRAPH_HEIGHT = 640;
export const MIN_RELATION_ZOOM = 0.35;
export const MAX_RELATION_ZOOM = 4;

export const RELATION_NODE_STYLE = {
  domain: { label: "도메인", color: "#F59E0B", border: "#FCD34D" },
  term: { label: "표준용어", color: "#6366F1", border: "#A5B4FC" },
  expression: { label: "변형표현", color: "#06B6D4", border: "#67E8F9" },
  rule: { label: "규칙", color: "#EC4899", border: "#F9A8D4" },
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

function tooltip(title: string, rows: [string, string | null][], hint?: string) {
  return (
    '<div style="max-width:280px;white-space:normal;overflow-wrap:anywhere;line-height:1.5">' +
    `<strong style="display:block;margin-bottom:6px;white-space:pre-wrap">${escapeHtml(title)}</strong>` +
    rows
      .filter(([, value]) => value)
      .map(
        ([label, value]) =>
          '<div style="display:grid;grid-template-columns:64px minmax(0,1fr);gap:8px;margin-top:4px">' +
          `<span style="opacity:0.7">${escapeHtml(label)}</span>` +
          `<span style="white-space:pre-wrap">${escapeHtml(value!)}</span></div>`,
      )
      .join("") +
    (hint ? `<p style="margin:8px 0 0;opacity:0.7;font-size:11px">${escapeHtml(hint)}</p>` : "") +
    "</div>"
  );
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
  const textColor = dark ? "#E2E8F0" : "#475569";
  const mutedLine = dark ? "#64748B" : "#CBD5E1";
  const surface = dark ? "#0F172A" : "#FFFFFF";
  const data: GraphNode[] = nodes.map((node) => {
    const palette = RELATION_NODE_STYLE[node.kind];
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
      symbolSize: Math.min(55, (degree ? 23 : 20) + Math.log2(degree + 1) * 7),
      cursor: "pointer",
      itemStyle: {
        color: palette.color,
        borderColor: surface,
        borderWidth: 2,
        borderType: node.status === "CANDIDATE" ? "dashed" : "solid",
        shadowBlur: 9,
        shadowColor: `${palette.color}30`,
      },
      label: {
        show:
          nodes.length <= 60 ||
          degree >= 3 ||
          (degree > 0 && (node.kind === "domain" || node.kind === "term")),
        position: "bottom",
        distance: 8,
        formatter: () => node.label.replace(/[\r\n]+/g, " "),
        color: textColor,
        fontSize: 11,
        lineHeight: 17,
        fontWeight: 500,
        width: 132,
        overflow: "truncate",
        ellipsis: "…",
        textBorderColor: surface,
        textBorderWidth: 3,
      },
      tooltip: {
        formatter: () =>
          tooltip(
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
      emphasis: {
        scale: 1.22,
        itemStyle: {
          shadowBlur: 26,
          shadowColor: `${palette.color}99`,
          borderColor: palette.border,
          borderWidth: 3,
        },
        label: { show: true, fontSize: 12, fontWeight: 600, color: dark ? "#FFFFFF" : "#0F172A" },
      },
      select: {
        itemStyle: {
          borderColor: palette.border,
          borderWidth: 4,
          shadowBlur: 22,
          shadowColor: `${palette.color}80`,
        },
        label: { show: true, fontSize: 12, fontWeight: 700, color: dark ? "#FFFFFF" : "#0F172A" },
      },
    };
  });

  return {
    backgroundColor: "transparent",
    animation: !view.reducedMotion,
    animationDuration: 480,
    animationDurationUpdate: 240,
    animationEasingUpdate: "cubicOut",
    tooltip: {
      trigger: "item",
      confine: true,
      backgroundColor: surface,
      borderColor: dark ? "#334155" : "#E2E8F0",
      textStyle: { color: textColor, fontSize: 12 },
      extraCssText: "border-radius:12px;box-shadow:0 8px 30px #0f172a12;",
    },
    aria: {
      enabled: true,
      description: `${nodes.length}개 항목과 ${visibleEdges.length}개 연결로 이루어진 거버넌스 관계도`,
    },
    series: [
      {
        id: "governance-relations",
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
        scaleLimit: { min: MIN_RELATION_ZOOM, max: MAX_RELATION_ZOOM },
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
          lineStyle: { color: mutedLine, width: 1.1, opacity: dark ? 0.65 : 0.85, curveness: 0.1 },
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
              tooltip(edge.label, [
                ["시작", nodesById.get(edge.source)!.label],
                ["대상", nodesById.get(edge.target)!.label],
              ]),
          },
        })),
        edgeSymbol: ["none", "arrow"],
        edgeSymbolSize: [0, 4],
        edgeLabel: {
          color: textColor,
          fontSize: 11,
          backgroundColor: surface,
          borderRadius: 5,
          padding: [3, 6],
        },
        emphasis: { focus: "adjacency", scale: 1.22 },
        blur: {
          itemStyle: { opacity: 0.16 },
          label: { opacity: 0.18 },
          lineStyle: { opacity: 0.08 },
        },
      },
    ],
  };
}
