"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */

import type { EChartsOption } from "echarts";
import { SankeyChart } from "echarts/charts";

import { EChart } from "@/components/ardp/echarts";
import { echarts } from "@/lib/charts/echarts";
import { ECHARTS_THEME, type SankeyColors } from "@/lib/charts/theme";

echarts.use([SankeyChart]);

const LABEL_RICH = {
  title: { color: "#334155", fontSize: 12, fontWeight: 600, lineHeight: 16 },
  value: { color: "#0f172a", fontSize: 14, fontWeight: 700, lineHeight: 16 },
  meta: { color: "#64748b", fontSize: 10, lineHeight: 16 },
} as const;

function nodeColor(colors: SankeyColors, id: string, role?: string) {
  if (role === "source") return colors.source;
  if (role === "process") return colors.scan;
  const color = colors[id as keyof SankeyColors];
  return typeof color === "string" ? color : colors.fallback;
}

function buildSankeyData(step: any, connections: any[]) {
  const results = step.pipelineStatuses
    .filter((status: any) => ["COMPLETED", "FAILED", "ABORTED"].includes(status.id))
    .map((status: any) => ({
      id: status.id === "COMPLETED" ? "success" : status.id === "FAILED" ? "failed" : "excluded",
      label: status.label,
      value: status.value,
      role: "result",
    }));

  if (step.id === "collect") {
    const sources = connections.map((connection: any, index: number) => ({
      id: `connection-${index}`,
      label: connection.name,
      value: connection.total,
      color: ECHARTS_THEME.categorical[index % ECHARTS_THEME.categorical.length],
      role: "source",
    }));
    return {
      nodes: [...sources, { id: "collection", label: "수집", value: step.total }, ...results],
      links: [
        ...sources.map((source: any) => ({
          source: source.id,
          target: "collection",
          value: source.value,
        })),
        ...results.map((result: any) => ({
          source: "collection",
          target: result.id,
          value: result.value,
        })),
      ],
    };
  }

  if (step.id === "extract") {
    const sources = step.inputFileTypes.map((file: any, index: number) => ({
      id: `file-${file.type.toLowerCase()}`,
      label: file.type,
      value: file.count,
      color: ECHARTS_THEME.categorical[index % ECHARTS_THEME.categorical.length],
      detail: file.includes?.length ? "정형 · 반정형 포함" : undefined,
      role: "source",
    }));
    return {
      nodes: [...sources, { id: "extract", label: "추출", value: step.total, role: "process" }, ...results],
      links: [
        ...sources.map((source: any) => ({
          source: source.id,
          target: "extract",
          value: source.value,
        })),
        ...results.map((result: any) => ({
          source: "extract",
          target: result.id,
          value: result.value,
        })),
      ],
    };
  }

  return {
    nodes: [{ id: "input", label: "입력", value: step.total }, ...results],
    links: results.map((result: any) => ({
      source: "input",
      target: result.id,
      value: result.value,
    })),
  };
}

function createSankeyOption(step: any, colors: SankeyColors): EChartsOption {
  const total = Number(step.total) || 0;

  return {
    animationDuration: 450,
    tooltip: {
      trigger: "item",
      padding: [8, 10],
      formatter: (params: any) => {
        const value = Number(params.data?.value ?? params.value) || 0;
        const percent = total ? ((value / total) * 100).toFixed(1) : "0.0";

        if (params.dataType === "edge") {
          const source = step.nodes.find((node: any) => node.id === params.data.source);
          const target = step.nodes.find((node: any) => node.id === params.data.target);
          return `<div style="color:#334155;font-size:12px;font-weight:600;line-height:16px">${source?.label ?? params.data.source} → ${target?.label ?? params.data.target}</div><div style="margin-top:4px;color:#0f172a;font-size:14px;font-weight:700;line-height:16px">${value.toLocaleString()} <span style="color:#64748b;font-size:10px;font-weight:400">· ${percent}%</span></div>`;
        }

        const node = step.nodes.find((item: any) => item.id === params.name);
        const detail = node?.detail
          ? `<div style="margin-top:2px;color:#64748b;font-size:10px">${node.detail}</div>`
          : "";
        return `<div style="color:#334155;font-size:12px;font-weight:600;line-height:16px">${node?.label ?? params.name}</div>${detail}<div style="margin-top:4px;color:#0f172a;font-size:14px;font-weight:700;line-height:16px">${value.toLocaleString()} <span style="color:#64748b;font-size:10px;font-weight:400">· ${percent}%</span></div>`;
      },
    },
    series: [
      {
        type: "sankey",
        draggable: false,
        left: 112,
        right: 128,
        top: 12,
        bottom: 12,
        nodeWidth: 14,
        nodeGap: 18,
        emphasis: { focus: "adjacency" },
        lineStyle: {
          color: "source",
          opacity: colors.linkOpacity,
          curveness: 0.5,
        },
        label: {
          show: true,
          distance: 8,
        },
        data: step.nodes.map((node: any) => {
          const color = node.color ?? nodeColor(colors, node.id, node.role);

          return {
            name: node.id,
            value: node.value,
            itemStyle: { color },
            label: {
              position: node.role === "source" ? "left" : "right",
              align: node.role === "source" ? "right" : "left",
              formatter: `{title|${node.label}}`,
              rich: {
                ...LABEL_RICH,
                marker: { color, fontSize: 10, lineHeight: 16 },
              },
            },
          };
        }),
        links: step.links,
      },
    ],
  };
}

export function JobSankeyChart({
  step,
  connections,
  colors = ECHARTS_THEME.sankey,
}: {
  step: any;
  connections: any[];
  colors?: SankeyColors;
}) {
  const sankeyData = buildSankeyData(step, connections);
  const chartStep = { ...step, ...sankeyData };

  if (!sankeyData.nodes.length) {
    return (
      <div className="text-muted-foreground flex h-72 items-center justify-center text-sm">
        표시할 흐름 데이터가 없습니다.
      </div>
    );
  }

  const option = createSankeyOption(chartStep, colors);

  return (
    <div className="relative h-72">
      <EChart option={option} height={288} />
    </div>
  );
}
