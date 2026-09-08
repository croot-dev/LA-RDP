import type { EChartsOption, GraphSeriesOption, TooltipComponentOption } from "echarts";

import type { Expression, TermDetail, TermStatus } from "@/lib/api/terms";

import { getDomainLabel, getExpressionTypeLabel, getStatusLabel } from "./term-ui";

/** 표현이 적어도 hub 가 답답하지 않을 최소 높이. */
const MIN_HEIGHT = 200;
export const MAX_HEIGHT = 440;

export const MIN_ZOOM = 0.4;
export const MAX_ZOOM = 2.4;

const NODE_W = 112;
const NODE_H = 44;
const HUB_W = 124;
const HUB_H = 52;

interface GraphViewport {
  width: number;
  height: number;
}
type TermGraphLayout = ReturnType<typeof getTermGraphLayout>;

/**
 * 표현 수에 맞춘 그래프 높이.
 *
 * @remarks
 * 내용 범위는 초기 좌표와 force 배치 여유로 계산하고 보이는 영역만 {@link MAX_HEIGHT} 로 제한한다.
 *
 * @param expressionCount - 표시할 변형표현 수
 * @returns 픽셀 단위 높이
 */
export function getTermGraphHeight(expressionCount: number) {
  return getTermGraphLayout(expressionCount).height;
}

/** 타원형 동심원에 배치하고 실제 박스끼리 겹치면 해당 원을 넓힌다. */
export function getTermGraphLayout(count: number) {
  // 적은 표현까지 대량 데이터의 여유 공간으로 맞추면 초기 화면이 과도하게 축소된다.
  const forceExtent =
    count > 2
      ? Math.ceil(Math.sqrt(count) * (count <= 8 ? 100 : 180) + (count <= 8 ? 300 : 400))
      : 0;
  const positions: { x: number; y: number }[] = [];
  let radius = 1.5;
  let ring = 0;
  const overlaps = (a: { x: number; y: number }, b: { x: number; y: number }) =>
    Math.abs(a.x - b.x) < NODE_W + 24 && Math.abs(a.y - b.y) < NODE_H + 24;
  while (positions.length < count) {
    const size = Math.min(count - positions.length, 8 + ring * 8);
    let candidates: { x: number; y: number }[];
    for (;;) {
      candidates = Array.from({ length: size }, (_, index) => {
        const angle =
          (index * Math.PI * 2) / size +
          (size <= 2 ? 0 : -Math.PI / 2) +
          (ring % 2 ? Math.PI / size : 0);
        return { x: Math.cos(angle) * radius * 120, y: Math.sin(angle) * radius * 64 };
      });
      const occupied = [{ x: 0, y: 0 }, ...positions];
      if (
        candidates.every((point, index) =>
          [...occupied, ...candidates.slice(0, index)].every((other) => !overlaps(point, other)),
        )
      )
        break;
      radius += 0.1;
    }
    positions.push(...candidates);
    radius += 1.3;
    ring += 1;
  }
  return {
    positions,
    width: Math.max(
      forceExtent,
      480,
      Math.ceil(Math.max(0, ...positions.map((point) => Math.abs(point.x))) * 2 + NODE_W + 48),
    ),
    height: Math.max(
      forceExtent,
      MIN_HEIGHT,
      Math.ceil(Math.max(0, ...positions.map((point) => Math.abs(point.y))) * 2 + HUB_H + 96),
    ),
  };
}

/** 화면 맞춤 배율과 읽기 크기를 별도로 계산한다. */
function getTermGraphSizing(count: number, layout: TermGraphLayout, viewport?: GraphViewport) {
  const plotHeight = layout.height - 96;
  const fit = viewport
    ? Math.min(
        1,
        Math.max(1, viewport.width - 24) / layout.width,
        Math.max(1, viewport.height - 72) / plotHeight,
      )
    : 1;
  // 전체 맞춤 배율과 읽기 크기를 분리한다. 많은 표현도 최소 11px 글씨를 유지한다.
  const nodeFit = Math.max(11 / 12, Math.min(1, fit * 1.15));
  // 밀집 그래프에서는 노드만 키우면 겹친다. 간격도 읽기 크기에 맞추고 pan/zoom으로 탐색한다.
  const positionFit = count > 8 ? Math.max(fit, nodeFit) : fit;

  return { plotHeight, nodeFit, positionFit };
}

/** ECharts의 노드 선언에서 빠진 개별 툴팁과 강조 배율을 명시한다. */
type GraphNode = Extract<NonNullable<GraphSeriesOption["data"]>[number], { id?: string }> & {
  tooltip?: TooltipComponentOption;
  emphasis?: GraphSeriesOption["emphasis"];
  silent?: boolean;
};

/**
 * 표현 유형별 색.
 *
 * @remarks
 * 배경은 옅게, 테두리와 글자는 진하게 둔다. 노드를 진한 색으로 채우면 다섯 색이
 * 서로 경쟁해 중심이 흐려진다.
 */
export const TYPE_PALETTE = [
  { bg: "#eef4fb", border: "#7ea8d4", text: "#2d5f8a" },
  { bg: "#eef7f3", border: "#7fbfa4", text: "#2f6f57" },
  { bg: "#f6f0f9", border: "#b193c9", text: "#6b4a86" },
  { bg: "#fdf4e8", border: "#dcae72", text: "#8a6224" },
  { bg: "#fdeff0", border: "#dc9298", text: "#8f434b" },
] as const;

const STATUS_STYLE: Record<
  TermStatus,
  { bg?: string; border?: string; text?: string; line: "solid" | "dashed" | "dotted" }
> = {
  ACTIVE: { line: "solid" },
  CANDIDATE: { bg: "#fff7ed", border: "#fb923c", text: "#9a3412", line: "dashed" },
  INACTIVE: { bg: "#f8fafc", border: "#94a3b8", text: "#64748b", line: "dashed" },
  REJECTED: { bg: "#fef2f2", border: "#f87171", text: "#991b1b", line: "dotted" },
};

const HUB_COLOR = "#174e73";
const LINE = "#cbd5e1";

/** 데이터 순서가 바뀌어도 같은 유형이 같은 색을 갖도록 문자열로 팔레트를 고른다. */
export function getTypePalette(type: string) {
  let hash = 0;
  for (const character of type) hash = (hash * 31 + character.charCodeAt(0)) >>> 0;
  return TYPE_PALETTE[hash % TYPE_PALETTE.length];
}

function escapeHtml(value: string) {
  return value.replace(
    /[&<>"']/g,
    (character) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]!,
  );
}

/** 노드·관계의 상세 정보를 같은 구조로 표시하고 긴 값과 줄바꿈을 보존한다. */
function detailTooltip(title: string, rows: [string, string][]) {
  return (
    '<div style="max-width:280px;white-space:normal;overflow-wrap:anywhere;line-height:1.5;font-size:0.75em">' +
    `<strong style="display:block;margin-bottom:8px;white-space:pre-wrap">${escapeHtml(title)}</strong>` +
    rows
      .filter(([, value]) => value.trim())
      .map(
        ([label, value]) =>
          '<div style="display:grid;grid-template-columns:64px minmax(0,1fr);gap:8px;margin-top:4px">' +
          `<span style="opacity:0.7">${escapeHtml(label)}</span>` +
          `<span style="white-space:pre-wrap">${escapeHtml(value)}</span></div>`,
      )
      .join("") +
    "</div>"
  );
}

/** 좌표 범위와 화면의 종횡비를 맞추는 보이지 않는 네 점. */
function createAnchors(layout: TermGraphLayout): GraphNode[] {
  const plotHeight = layout.height - 96;
  return [
    [-layout.width / 2, -plotHeight / 2],
    [layout.width / 2, -plotHeight / 2],
    [-layout.width / 2, plotHeight / 2],
    [layout.width / 2, plotHeight / 2],
  ].map(([x, y], index) => ({
    id: `anchor-${index}`,
    value: 0,
    name: "",
    x,
    y,
    fixed: true,
    silent: true,
    symbolSize: 0.1,
    itemStyle: { opacity: 0 },
    label: { show: false },
    tooltip: { show: false },
  }));
}

/** 중심 표준용어의 노드. */
function createHubNode(term: TermDetail): GraphNode {
  return {
    id: "hub",
    value: 1,
    name: term.term_nm,
    x: 0,
    y: 0,
    // 용어를 동심원의 중앙에 둔다.
    fixed: true,
    symbol: "roundRect",
    symbolSize: [HUB_W, HUB_H],
    itemStyle: {
      color: HUB_COLOR,
      borderWidth: 0,
      shadowBlur: 12,
      shadowColor: "rgba(16,47,71,0.18)",
      shadowOffsetY: 3,
    },
    label: {
      color: "#ffffff",
      fontSize: 13,
      fontWeight: 600,
      align: "center",
      verticalAlign: "middle",
      width: HUB_W - 20,
      height: 20,
      lineHeight: 20,
      overflow: "truncate",
      ellipsis: "…",
    },
    tooltip: {
      formatter: () =>
        detailTooltip(term.term_nm, [
          ["구분", "표준용어"],
          ["Domain", getDomainLabel(term.domain_cd)],
          ["상태", getStatusLabel(term.status)],
          ["출처", term.origin],
          ["설명", term.description],
        ]),
    },
    emphasis: { scale: false },
  };
}

/** 표현의 상태와 유형을 박스 스타일과 툴팁에 반영한다. */
function createExpressionNode(
  term: TermDetail,
  expression: Expression,
  position: { x: number; y: number },
): GraphNode {
  const { x, y } = position;
  const statusStyle = STATUS_STYLE[expression.status];
  const palette =
    expression.status === "ACTIVE" ? getTypePalette(expression.expression_type) : statusStyle;

  return {
    id: String(expression.expression_id),
    value: 1,
    name: expression.expression,
    x,
    y,
    symbol: "roundRect",
    symbolSize: [NODE_W, NODE_H],
    itemStyle: {
      color: palette.bg,
      borderColor: palette.border,
      borderWidth: 1,
      borderType: statusStyle.line,
    },
    label: {
      color: palette.text,
      fontSize: 12,
      fontWeight: 500,
      align: "center",
      verticalAlign: "middle",
      width: NODE_W - 20,
      // 한 줄로 고정. 높이를 지정하지 않으면 긴 표현이 줄바꿈해 상자 밖으로 넘친다.
      height: 18,
      lineHeight: 18,
      overflow: "truncate",
      ellipsis: "…",
    },
    tooltip: {
      formatter: () =>
        detailTooltip(expression.expression, [
          ["구분", "변형표현"],
          ["관계 유형", getExpressionTypeLabel(expression.expression_type)],
          ["표준용어", term.term_nm],
          ["상태", getStatusLabel(expression.status)],
          ["출처", expression.origin],
        ]),
    },
    emphasis: {
      // 강조 중에도 박스 크기를 유지하고 테두리와 그림자로 구분한다.
      scale: false,
      itemStyle: {
        color: "#ffffff",
        borderWidth: 2,
        shadowBlur: 14,
        shadowColor: "rgba(16,47,71,0.22)",
      },
      label: { fontWeight: 700 },
    },
  };
}

/** 중심 용어와 표현을 연결하는 관계선. */
function createExpressionLink(term: TermDetail, expression: Expression, index: number) {
  const count = term.expressions.length;
  return {
    source: "hub",
    target: String(expression.expression_id),
    // 연결선 길이를 다르게 해 표현이 동일한 원 위로 정렬되지 않게 한다.
    value: (index * 7) % Math.max(1, count),
    // 유형은 관계선에만 적는다. 노드에 함께 적으면 표현 이름과 경쟁한다.
    label: { formatter: getExpressionTypeLabel(expression.expression_type) },
    tooltip: {
      // 라벨을 숨긴 밀집 그래프에서도 관계 유형과 양 끝의 전체 이름을 확인한다.
      formatter: () =>
        detailTooltip(getExpressionTypeLabel(expression.expression_type), [
          ["표준용어", term.term_nm],
          ["표현", expression.expression],
          ["상태", getStatusLabel(expression.status)],
        ]),
    },
    lineStyle: {
      color: LINE,
      width: 1,
      type: STATUS_STYLE[expression.status].line,
    },
    emphasis: { lineStyle: { width: 2, color: "#94a3b8" } },
  };
}

/** 노드 순서는 앵커 → 중심 용어 → 표현으로 유지한다. */
function createTermGraphData(term: TermDetail, layout: TermGraphLayout) {
  return {
    nodes: [
      ...createAnchors(layout),
      createHubNode(term),
      ...term.expressions.map((expression, index) =>
        createExpressionNode(term, expression, layout.positions[index]),
      ),
    ],
    links: term.expressions.map((expression, index) =>
      createExpressionLink(term, expression, index),
    ),
  };
}

/** 박스·테두리·텍스트를 동일한 배율로 조정한다. */
function scaleGraphNode(node: GraphNode, nodeFit: number): GraphNode {
  return {
    ...node,
    itemStyle: {
      ...node.itemStyle,
      borderWidth: (node.itemStyle?.borderWidth ?? 0) * nodeFit,
    },
    symbolSize: Array.isArray(node.symbolSize)
      ? node.symbolSize.map((size) => size * nodeFit)
      : node.symbolSize,
    label: node.label
      ? {
          ...node.label,
          fontSize:
            typeof node.label.fontSize === "number" ? node.label.fontSize * nodeFit : undefined,
          width: typeof node.label.width === "number" ? node.label.width * nodeFit : undefined,
          height: typeof node.label.height === "number" ? node.label.height * nodeFit : undefined,
          lineHeight:
            typeof node.label.lineHeight === "number" ? node.label.lineHeight * nodeFit : undefined,
        }
      : undefined,
  };
}

const EDGE_LABEL_MAX_COUNT = 8;

/** 배치·표시 데이터·화면 크기를 조합해 ECharts 옵션을 생성한다. */
export function createTermGraphOption(
  term: TermDetail,
  viewport?: GraphViewport,
): EChartsOption & { series: [GraphSeriesOption] } {
  const count = term.expressions.length;
  const layout = getTermGraphLayout(count);
  const { plotHeight, nodeFit, positionFit } = getTermGraphSizing(count, layout, viewport);
  const { nodes, links } = createTermGraphData(term, layout);
  const showEdgeLabel = count <= EDGE_LABEL_MAX_COUNT;

  return {
    // 기존 데이터 순서대로 등장 시간을 지연한다.
    animationDuration: 320,
    animationEasing: "cubicOut",
    animationDelay: (index: number) => index * 24,
    animationDurationUpdate: 180,
    animationEasingUpdate: "cubicOut",
    tooltip: {
      trigger: "item",
      confine: true,
      enterable: true,
      hideDelay: 200,
      extraCssText: "max-height:240px;overflow-y:auto;",
    },
    aria: {
      enabled: true,
      description: `${term.term_nm} 표준용어와 ${term.expressions.length}개 변형표현의 관계도`,
    },
    series: [
      {
        type: "graph",
        layout: count > 2 ? "force" : "none",
        force: {
          repulsion: [0, 800],
          edgeLength: [120, Math.max(120, Math.sqrt(count) * 65)],
          gravity: 0.015,
          friction: 0.2,
          layoutAnimation: true,
        },
        draggable: count > 2,
        // 좌표계뿐 아니라 박스와 라벨도 같은 비율로 맞춰 전체 보기에서 겹침을 방지한다.
        data: nodes.map((node) => scaleGraphNode(node, nodeFit)),
        links,
        // 드래그로 옮기고 휠로 확대한다. 그래프 위에서는 휠이 확대에 쓰이므로
        // 드로어를 내리려면 그래프 밖에서 굴린다.
        roam: true,
        scaleLimit: { min: MIN_ZOOM, max: MAX_ZOOM },
        // 데이터와 표시 영역의 종횡비를 유지하면서 화면 배율을 적용한다.
        left: "center",
        top: viewport ? "middle" : 48,
        width: layout.width * positionFit,
        height: plotHeight * positionFit,
        edgeLabel: {
          // 표현이 많을 때 관계명이 서로 겹쳐 오히려 구조 파악을 방해한다.
          show: showEdgeLabel,
          fontSize: 11,
          fontWeight: 500,
          lineHeight: 16,
          color: "#64748b",
          backgroundColor: "#ffffff",
          padding: [3, 6],
          borderRadius: 3,
        },
        label: { show: true, position: "inside" as const },
        // hover 한 노드와 그 관계선만 남기고 나머지는 흐려진다.
        emphasis: { focus: "adjacency" },
        blur: {
          itemStyle: { opacity: 0.25 },
          label: { opacity: 0.3 },
          lineStyle: { opacity: 0.15 },
        },
      },
    ],
  };
}
