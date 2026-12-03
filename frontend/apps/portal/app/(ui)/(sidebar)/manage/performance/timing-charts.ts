import dayjs from "dayjs";
import type { EChartsOption } from "echarts";

import type { TimingPoint } from "@/lib/api/performance";
import { ECHARTS_THEME } from "@/lib/charts/theme";

import { type Bar, duration, type SegmentKind, STAGE_ORDER } from "./timing-stats";

const resolvedVars = new Map<"light" | "dark", Map<string, string>>();

/**
 * 옵션 안의 CSS 변수 색을 현재 테마의 실제 값으로 치환한 사본.
 *
 * @remarks
 * canvas renderer 는 `var(--x)` 를 해석하지 못해 색이 기본값으로 그려지기 때문. 해석한 값은
 * 테마별로 캐시. `point` 는 화면 데이터라 그대로 유지.
 */
export function resolveCssVars<T>(option: T, theme: "light" | "dark"): T {
  if (typeof window === "undefined") return option;
  const style = getComputedStyle(document.documentElement);
  const cache = resolvedVars.get(theme) ?? new Map<string, string>();
  resolvedVars.set(theme, cache);
  const walk = (value: unknown): unknown => {
    if (typeof value === "string") {
      const name = /^var\((--[\w-]+)\)$/.exec(value)?.[1];
      if (!name) return value;
      const cached = cache.get(name);
      if (cached) return cached;
      const resolved = style.getPropertyValue(name).trim();
      // 정의되지 않은 변수는 캐시하지 않고 원래 값 유지.
      if (!resolved) return value;
      cache.set(name, resolved);
      return resolved;
    }
    if (Array.isArray(value)) return value.map(walk);
    if (value && typeof value === "object") {
      return Object.fromEntries(
        Object.entries(value).map(([key, item]) =>
          key === "point" ? [key, item] : [key, walk(item)],
        ),
      );
    }
    return value;
  };
  return walk(option) as T;
}

export function escapeHtml(value: unknown): string {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char] ?? char,
  );
}

export function tooltipSwatch(color: string, opacity = 1): string {
  return `<span style="display:inline-block;width:9px;height:9px;border-radius:2px;background:${color};opacity:${opacity};margin-right:5px;vertical-align:middle"></span>`;
}

const TOOLTIP = {
  confine: true,
  backgroundColor: ECHARTS_THEME.card,
  borderColor: ECHARTS_THEME.border,
  textStyle: { color: ECHARTS_THEME.foreground },
} as const;
const AXIS_LABEL = { color: ECHARTS_THEME.mutedForeground };
const SPLIT_LINE = { lineStyle: { color: ECHARTS_THEME.border } };

/** 한 화면에 보이는 행 수. 넘으면 세로 스크롤(dataZoom). */
export const VISIBLE_ROWS = 30;

/** 대기 구간 색. 대기는 회색 계열, 처리는 Stage 색, 실패는 주의 색으로 구분. */
const WAIT_STYLE: Readonly<
  Record<Exclude<SegmentKind, "steps">, { color: string; opacity: number }>
> = {
  queue: { color: ECHARTS_THEME.mutedForeground, opacity: 0.2 },
  inner: { color: ECHARTS_THEME.mutedForeground, opacity: 0.65 },
  tail: { color: ECHARTS_THEME.mutedForeground, opacity: 0.4 },
  failed: { color: ECHARTS_THEME.attention, opacity: 1 },
};

/** 구간 막대의 색. `steps` 는 그 run 의 Stage 색, 사슬 밖 run 은 `primary`. */
export function barStyle(kind: SegmentKind, lane: string): { color: string; opacity: number } {
  if (kind !== "steps") return WAIT_STYLE[kind];
  const index = STAGE_ORDER.indexOf(lane);
  return {
    color: index < 0 ? ECHARTS_THEME.primary : ECHARTS_THEME.categorical[index],
    opacity: 1,
  };
}

/**
 * 타임라인 행.
 *
 * @remarks
 * `muted` 는 맥락 행(같은 시간 다른 run). 라벨을 흐리게 표시. `group` 이 같은 연속 행은 한 묶음이고
 * 묶음마다 배경을 번갈아 칠해 구분.
 */
export type GanttRow = { key: string; label: string; muted?: boolean; group?: number };
/** 막대 하나. `thin` 은 맥락 막대라 행 높이의 일부만 차지. */
export type GanttBar = Bar & {
  row: number;
  color: string;
  opacity: number;
  tip: string;
  summaryGroup?: string;
  summaryKind?: string;
  thin?: boolean;
};

const vertical = (rows: number) =>
  rows > VISIBLE_ROWS
    ? [
        {
          type: "slider" as const,
          yAxisIndex: 0,
          right: 8,
          width: 14,
          startValue: 0,
          endValue: VISIBLE_ROWS - 1,
          showDetail: false,
        },
        { type: "inside" as const, yAxisIndex: 0, zoomOnMouseWheel: false, moveOnMouseWheel: true },
      ]
    : [];

/** 막대 하나를 행 높이의 `ratio` 만큼 그리는 custom series renderer. */
function rectRenderer(ratio: number) {
  return (_params: unknown, api: unknown) => {
    const tools = api as {
      value: (dimension: number) => number;
      coord: (point: number[]) => number[];
      size: (point: number[]) => number[];
      style: () => Record<string, unknown>;
    };
    const row = tools.value(0);
    const [x0, y] = tools.coord([tools.value(1), row]);
    const [x1] = tools.coord([tools.value(2), row]);
    // 4번째 값이 있으면 그 막대만의 높이 비율.
    const height = tools.size([0, 1])[1] * (tools.value(3) || ratio);
    return {
      type: "rect",
      shape: { x: x0, y: y - height / 2, width: Math.max(x1 - x0, 1), height },
      style: tools.style(),
    };
  };
}

/**
 * 구간 타임라인. 행이 문서 · run 시도, 막대가 구간 하나.
 *
 * @remarks
 * 행 라벨도 클릭 대상(`triggerEvent`). 클릭 이벤트의 `value` 는 행 `key`.
 *
 * @param relative - 참이면 막대 시각이 기준점부터의 경과(ms)이고 축도 경과로 표기. 서로 다른
 *   시각에 돈 작업들의 출발선을 맞춰 비교할 때 사용
 */
export function ganttOption(
  rows: GanttRow[],
  bars: GanttBar[],
  relative = false,
  rowTooltip: false | "summary" | "details" = false,
): EChartsOption {
  const byKey = new Map(rows.map((row) => [row.key, row]));
  const rowTips = new Map<
    number,
    Map<string, Map<string, { ms: number; color: string; opacity: number }>>
  >();
  if (rowTooltip) {
    for (const bar of [...bars].sort((a, b) => a.start - b.start)) {
      const tips = rowTips.get(bar.row) ?? new Map();
      const group = bar.summaryGroup ?? "작업";
      const kind = bar.summaryKind ?? "처리";
      const parts = tips.get(group) ?? new Map();
      const current = parts.get(kind);
      parts.set(kind, {
        ms: (current?.ms ?? 0) + bar.end - bar.start,
        color: bar.color,
        opacity: bar.opacity,
      });
      tips.set(group, parts);
      rowTips.set(bar.row, tips);
    }
  }
  const rowTipHtml = new Map<number, string>(
    [...rowTips].map(([row, tips]) => {
      const title = escapeHtml(rows[row]?.label ?? "");
      const body = [...tips]
        .map(
          ([group, parts]) =>
            `<tr style="border-top:1px solid ${ECHARTS_THEME.border}"><td style="padding:2px 5px 2px 0;vertical-align:top;font-weight:600;overflow-wrap:anywhere">${escapeHtml(group)}</td><td style="padding:2px 0;overflow-wrap:anywhere">${[...parts].map(([kind, part]) => `${tooltipSwatch(part.color, part.opacity)}${escapeHtml(kind)} ${duration(part.ms)}`).join(" / ")}</td></tr>`,
        )
        .join("");
      return [
        row,
        `<div style="width:min(320px,75vw);max-width:100%;font-size:11px;line-height:1.35;white-space:normal;overflow-wrap:anywhere"><div style="font-weight:600;margin-bottom:3px">${title}</div><table style="width:100%;border-collapse:collapse;table-layout:fixed"><colgroup><col style="width:30%"><col style="width:70%"></colgroup><tbody>${body}</tbody></table></div>`,
      ] as const;
    }),
  );
  if (rowTooltip === "details") {
    for (const row of rows.keys()) {
      const details = bars.filter((bar) => bar.row === row).sort((a, b) => a.start - b.start);
      rowTipHtml.set(
        row,
        `<div style="width:min(220px,70vw);max-width:100%;font-size:11px;line-height:1.35;white-space:normal;overflow-wrap:anywhere"><div style="font-weight:600;margin-bottom:3px">${escapeHtml(rows[row]?.label ?? "")}</div><table style="width:100%;border-collapse:collapse"><tbody>${details.map((bar) => `<tr><td style="padding:2px 8px 2px 0">${tooltipSwatch(bar.color, bar.opacity)}${escapeHtml(bar.summaryKind ?? "처리")}</td><td style="padding:2px 0;text-align:right;white-space:nowrap">${duration(bar.end - bar.start)}</td></tr>`).join("")}</tbody></table></div>`,
      );
    }
  }
  // 묶음별 행 범위. 홀수 번째 묶음만 배경을 칠해 번갈아 보이게 함.
  const groups: { first: number; last: number }[] = [];
  rows.forEach((row, index) => {
    const last = groups.at(-1);
    if (row.group == null) return;
    if (last && rows[last.last].group === row.group && last.last === index - 1) last.last = index;
    else groups.push({ first: index, last: index });
  });
  const anchor = bars[0]?.start ?? 0;
  return {
    animation: false,
    aria: { enabled: true },
    grid: {
      left: 8,
      right: rows.length > VISIBLE_ROWS ? 56 : 48,
      top: 8,
      bottom: 28,
      containLabel: true,
    },
    tooltip: {
      ...TOOLTIP,
      trigger: "item",
      enterable: Boolean(rowTooltip),
      formatter: (params) => (params as { data?: { tip?: string } }).data?.tip ?? "",
    },
    xAxis: {
      type: relative ? "value" : "time",
      min: relative ? 0 : undefined,
      axisLabel: {
        ...AXIS_LABEL,
        formatter: (value: number) =>
          relative ? duration(value) : dayjs(value).format("MM-DD HH:mm"),
        hideOverlap: true,
      },
      splitLine: SPLIT_LINE,
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: rows.map((row) => row.key),
      triggerEvent: true,
      axisLabel: {
        ...AXIS_LABEL,
        interval: 0,
        width: 220,
        overflow: "truncate",
        formatter: (key: string) => {
          const row = byKey.get(key);
          return row ? `{${row.muted ? "muted" : "main"}|${row.label}}` : key;
        },
        rich: {
          main: { color: ECHARTS_THEME.foreground, fontWeight: 600 },
          muted: { color: ECHARTS_THEME.mutedForeground, fontSize: 11 },
        },
      },
      axisTick: { show: false },
    },
    dataZoom: vertical(rows.length),
    series: [
      // 묶음 배경. 그리기 영역의 폭 전체에 걸침.
      {
        type: "custom",
        silent: true,
        z: 0,
        encode: { x: 2, y: [0, 1] },
        renderItem: ((params: unknown, api: unknown) => {
          const tools = api as {
            value: (dimension: number) => number;
            coord: (point: number[]) => number[];
            size: (point: number[]) => number[];
            style: () => Record<string, unknown>;
          };
          const area = (params as { coordSys: { x: number; width: number } }).coordSys;
          const half = tools.size([0, 1])[1] / 2;
          const top = tools.coord([tools.value(2), tools.value(0)])[1] - half;
          const bottom = tools.coord([tools.value(2), tools.value(1)])[1] + half;
          return {
            type: "rect",
            shape: { x: area.x, y: top, width: area.width, height: bottom - top },
            style: tools.style(),
          };
        }) as never,
        data: groups
          .filter((_, index) => index % 2 === 0)
          .map((group) => ({
            value: [group.first, group.last, anchor],
            // 색을 data 에 두는 이유: renderItem 안의 CSS 변수는 resolveCssVars 가 치환 불가.
            itemStyle: { color: ECHARTS_THEME.mutedForeground, opacity: 0.08 },
          })),
      },
      {
        type: "custom",
        clip: true,
        z: 2,
        encode: { x: [1, 2], y: 0 },
        renderItem: rectRenderer(0.62) as never,
        data: bars.map((bar) => ({
          value: [bar.row, bar.start, bar.end, bar.thin ? 0.3 : 0],
          tip: rowTipHtml.get(bar.row) ?? bar.tip,
          itemStyle: { color: bar.color, opacity: bar.opacity },
        })),
      },
      ...(rowTooltip
        ? [
            {
              type: "custom" as const,
              z: 3,
              encode: { y: 0 },
              renderItem: ((params: unknown, api: unknown) => {
                const tools = api as {
                  value: (dimension: number) => number;
                  coord: (point: number[]) => number[];
                  size: (point: number[]) => number[];
                };
                const area = (params as { coordSys: { x: number; width: number } }).coordSys;
                const row = tools.value(0);
                const height = tools.size([0, 1])[1];
                return {
                  type: "rect",
                  shape: {
                    x: area.x,
                    y: tools.coord([anchor, row])[1] - height / 2,
                    width: area.width,
                    height,
                  },
                  style: { fill: "rgba(0,0,0,0.001)" },
                };
              }) as never,
              data: rows.map((_, row) => ({
                value: [row],
                tip: rowTipHtml.get(row) ?? "",
              })),
            },
          ]
        : []),
    ],
  };
}

/** 섹션 타임라인 막대 하나. 시각은 run 의 첫 step 시작 기준 초. */
export type TimelineSpan = { row: number; start: number; end: number; point: TimingPoint };

/**
 * 의미 분석 run 하나의 섹션 타임라인. 행이 Chunk, 막대가 step 실행 한 건.
 *
 * @remarks
 * 보고 있는 step 만 Stage 색, 다른 step 은 회색. 막대가 위아래로 겹치면 그 Chunk 들이 동시에
 * 열려 있었다는 뜻이고, 의미 분석에서는 처리보다 LLM 차례를 기다린 시간에 가까움.
 */
export function chunkTimelineOption(
  rows: string[],
  spans: TimelineSpan[],
  activeStep: string,
): EChartsOption {
  const groups = [
    {
      name: activeStep,
      color: ECHARTS_THEME.categorical[STAGE_ORDER.indexOf("semantic")],
      opacity: 1,
    },
    { name: "다른 step", color: ECHARTS_THEME.mutedForeground, opacity: 0.35 },
  ];
  const rowTips = rows.map((label, row) => {
    const mine = spans.filter((span) => span.row === row);
    const active = mine.filter((span) => span.point.step === activeStep);
    const other = mine.filter((span) => span.point.step !== activeStep);
    const total = (items: TimelineSpan[]) =>
      items.reduce((sum, span) => sum + span.point.duration_ms, 0);
    const chunkLength = mine.find((span) => span.point.chunk_length != null)?.point.chunk_length;
    const concurrent = Math.max(0, ...mine.map((span) => span.point.concurrent_count ?? 0));
    return `<div style="width:min(240px,70vw);max-width:100%;font-size:11px;line-height:1.4;white-space:normal;overflow-wrap:anywhere"><b>${escapeHtml(label)}</b><div>${tooltipSwatch(groups[0].color)}${escapeHtml(activeStep)} · ${duration(total(active))}</div>${other.length ? `<div>${tooltipSwatch(groups[1].color, groups[1].opacity)}다른 step ${new Set(other.map((span) => span.point.step)).size}종 · ${duration(total(other))}</div>` : ""}${chunkLength != null ? `<div>문자 수 ${chunkLength.toLocaleString()}</div>` : ""}${concurrent > 0 ? `<div>최대 동시 Chunk ${concurrent}</div>` : ""}</div>`;
  });
  return {
    animation: false,
    aria: { enabled: true },
    grid: {
      left: 16,
      right: rows.length > VISIBLE_ROWS ? 40 : 24,
      top: 40,
      bottom: 32,
      containLabel: true,
    },
    legend: {
      top: 0,
      selectedMode: false,
      textStyle: AXIS_LABEL,
      data: groups.map((group) => group.name),
    },
    tooltip: {
      ...TOOLTIP,
      trigger: "item",
      formatter: (params) => (params as { data?: { tip?: string } }).data?.tip ?? "",
    },
    xAxis: {
      type: "value",
      name: "run 첫 step 후 경과(초)",
      nameLocation: "middle",
      nameGap: 28,
      min: 0,
      axisLabel: AXIS_LABEL,
      splitLine: SPLIT_LINE,
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: rows,
      axisLabel: { ...AXIS_LABEL, interval: 0 },
      axisTick: { show: false },
    },
    dataZoom: vertical(rows.length),
    series: [
      ...groups.map((group, index) => ({
        name: group.name,
        type: "custom" as const,
        clip: true,
        z: index ? 2 : 3,
        encode: { x: [1, 2], y: 0 },
        itemStyle: { color: group.color, opacity: group.opacity },
        renderItem: rectRenderer(0.6) as never,
        data: spans
          .filter((span) => (span.point.step === activeStep ? 0 : 1) === index)
          .map((span) => ({ value: [span.row, span.start, span.end], tip: rowTips[span.row] })),
      })),
      {
        type: "custom" as const,
        z: 4,
        encode: { y: 0 },
        renderItem: ((params: unknown, api: unknown) => {
          const tools = api as {
            value: (dimension: number) => number;
            coord: (point: number[]) => number[];
            size: (point: number[]) => number[];
          };
          const area = (params as { coordSys: { x: number; width: number } }).coordSys;
          const row = tools.value(0);
          const height = tools.size([0, 1])[1];
          return {
            type: "rect",
            shape: {
              x: area.x,
              y: tools.coord([0, row])[1] - height / 2,
              width: area.width,
              height,
            },
            style: { fill: "rgba(0,0,0,0.001)" },
          };
        }) as never,
        data: rows.map((_, row) => ({ value: [row], tip: rowTips[row] })),
      },
    ],
  };
}
