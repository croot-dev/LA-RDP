"use client";

import type { EChartsOption } from "echarts";
import { SankeyChart } from "echarts/charts";

import { EChart } from "@/components/ardp/echarts";
import { echarts } from "@/lib/charts/echarts";
import { ECHARTS_THEME, type SankeyColors } from "@/lib/charts/theme";

import type { SankeyData } from "./pipeline-data";

/**
 * 툴팁 콜백이 받는 값 중 이 그림이 쓰는 것.
 *
 * @remarks
 * echarts 의 `formatter` 는 차트 종류마다 다른 모양을 한 타입으로 받아 좁히기 어렵다.
 * sankey 가 실제로 넘기는 필드만 여기 적고 나머지는 보지 않는다.
 */
interface SankeyTooltipParams {
  /** 이음선이면 `edge`, 칸이면 없다 */
  dataType?: string;
  name?: string;
  value?: number;
  data: { value?: number; source?: string; target?: string };
}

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

function createSankeyOption(
  step: SankeyData & { total: number },
  colors: SankeyColors,
): EChartsOption {
  const total = step.total;

  return {
    animationDuration: 450,
    tooltip: {
      trigger: "item",
      padding: [8, 10],
      formatter: ((params: SankeyTooltipParams) => {
        const value = Number(params.data?.value ?? params.value) || 0;
        const percent = total ? ((value / total) * 100).toFixed(1) : "0.0";

        if (params.dataType === "edge") {
          const source = step.nodes.find((node) => node.id === params.data.source);
          const target = step.nodes.find((node) => node.id === params.data.target);
          return `<div style="color:#334155;font-size:12px;font-weight:600;line-height:16px">${source?.label ?? params.data.source} → ${target?.label ?? params.data.target}</div><div style="margin-top:4px;color:#0f172a;font-size:14px;font-weight:700;line-height:16px">${value.toLocaleString()} <span style="color:#64748b;font-size:10px;font-weight:400">· ${percent}%</span></div>`;
        }

        const node = step.nodes.find((item) => item.id === params.name);
        const detail = node?.detail
          ? `<div style="margin-top:2px;color:#64748b;font-size:10px">${node.detail}</div>`
          : "";
        return `<div style="color:#334155;font-size:12px;font-weight:600;line-height:16px">${node?.label ?? params.name}</div>${detail}<div style="margin-top:4px;color:#0f172a;font-size:14px;font-weight:700;line-height:16px">${value.toLocaleString()} <span style="color:#64748b;font-size:10px;font-weight:400">· ${percent}%</span></div>`;
        // echarts 의 formatter 타입은 차트 종류를 모두 합친 union 이라 그대로는 안 맞는다.
      }) as unknown as string,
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
        layoutIterations: 0,
        lineStyle: {
          color: "source",
          opacity: colors.linkOpacity,
          curveness: 0.5,
        },
        label: {
          show: true,
          distance: 8,
        },
        data: step.nodes.map((node) => {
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

/** {@link JobSankeyChart} 의 props. */
export interface JobSankeyChartProps {
  /** 그릴 흐름. 단계마다 조립 방법이 달라 호출부가 만들어 넘긴다 */
  data: SankeyData;
  /** 비율 표기의 분모. 없으면 칸 값의 비율을 내지 않는다 */
  total: number;
  colors?: SankeyColors;
}

/**
 * 단계 하나의 흐름도.
 *
 * @remarks
 * 조립은 `pipeline-data.ts` 가 한다 — 단계마다 원천이 무엇인지가 달라(수집은
 * Connection, 추출은 파일 형식) 이 컴포넌트에 넣으면 유형 분기가 그림 코드에 섞인다.
 */
export function JobSankeyChart({
  data,
  total,
  colors = ECHARTS_THEME.sankey,
}: JobSankeyChartProps) {
  if (!data.nodes.length) {
    return (
      <div className="text-muted-foreground flex h-72 items-center justify-center text-sm">
        표시할 흐름 데이터가 없습니다.
      </div>
    );
  }

  const option = createSankeyOption({ ...data, total }, colors);

  return (
    <div className="relative h-72">
      <EChart option={option} height={288} />
    </div>
  );
}
