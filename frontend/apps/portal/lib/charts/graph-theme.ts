import type { GraphSeriesOption, TooltipComponentOption } from "echarts";
import { escapeHtml } from "@/lib/utils";

export const GRAPH_PALETTE = {
  amber: { color: "#F59E0B", border: "#FCD34D" },
  indigo: { color: "#6366F1", border: "#A5B4FC" },
  cyan: { color: "#06B6D4", border: "#67E8F9" },
  pink: { color: "#EC4899", border: "#F9A8D4" },
};

export function graphTheme(dark: boolean) {
  const text = dark ? "#E2E8F0" : "#475569";
  const surface = dark ? "#0F172A" : "#FFFFFF";
  return {
    text,
    surface,
    activeText: dark ? "#FFFFFF" : "#0F172A",
    tooltip: {
      trigger: "item",
      confine: true,
      backgroundColor: surface,
      borderColor: dark ? "#334155" : "#E2E8F0",
      textStyle: { color: text, fontSize: 12 },
      extraCssText: "border-radius:12px;box-shadow:0 8px 30px #0f172a12;",
    } satisfies TooltipComponentOption,
    line: {
      color: dark ? "#64748B" : "#CBD5E1",
      width: 1.1,
      opacity: dark ? 0.65 : 0.85,
      curveness: 0.1,
    },
    blur: {
      itemStyle: { opacity: 0.16 },
      label: { opacity: 0.18 },
      lineStyle: { opacity: 0.08 },
    } satisfies GraphSeriesOption["blur"],
  };
}

/** 관계 탐색의 시각 스타일을 공유하되 작은 분석 노드는 강조 두께도 줄인다. */
export function graphNodeTheme(
  palette: { color: string; border: string },
  theme: ReturnType<typeof graphTheme>,
  compact = false,
) {
  return {
    itemStyle: {
      color: palette.color,
      borderColor: theme.surface,
      borderWidth: 2,
      shadowBlur: compact ? 4 : 9,
      shadowColor: `${palette.color}30`,
    },
    label: {
      position: "bottom" as const,
      distance: compact ? 5 : 8,
      color: theme.text,
      fontSize: 11,
      lineHeight: 17,
      fontWeight: 500,
      width: 132,
      overflow: "truncate" as const,
      ellipsis: "…",
      textBorderColor: theme.surface,
      textBorderWidth: 2,
    },
    emphasis: {
      scale: compact ? 1.12 : 1.22,
      itemStyle: {
        shadowBlur: compact ? 6 : 26,
        shadowColor: `${palette.color}99`,
        borderColor: palette.border,
        borderWidth: compact ? 2 : 3,
      },
      label: { show: true, fontSize: 12, fontWeight: 600, color: theme.activeText },
    },
    select: {
      itemStyle: {
        borderColor: palette.border,
        borderWidth: compact ? 2 : 4,
        shadowBlur: compact ? 8 : 22,
        shadowColor: `${palette.color}80`,
      },
      label: { show: true, fontSize: 12, fontWeight: 700, color: theme.activeText },
    },
  };
}

export function graphTooltip(title: string, rows: [string, string | null][], hint?: string) {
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
