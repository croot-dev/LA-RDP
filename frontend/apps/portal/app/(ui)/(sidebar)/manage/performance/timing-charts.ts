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
export function ganttOption(rows: GanttRow[], bars: GanttBar[], relative = false): EChartsOption {
  const byKey = new Map(rows.map((row) => [row.key, row]));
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
          tip: bar.tip,
          itemStyle: { color: bar.color, opacity: bar.opacity },
        })),
      },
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
      formatter: (params) => {
        const span = (params as { data?: { span?: TimelineSpan } }).data?.span;
        if (!span) return "";
        const { point } = span;
        return `<div style="line-height:1.6"><b>${escapeHtml(rows[span.row])}</b> · ${escapeHtml(point.step)}<br/>
          시간: ${duration(point.duration_ms)}<br/>
          run 시작 후 ${duration(span.start * 1000)} ~ ${duration(span.end * 1000)}<br/>
          동시 진행 Chunk: ${point.concurrent_count?.toLocaleString() ?? "기록없음"}<br/>
          Chunk 문자 수: ${point.chunk_length?.toLocaleString() ?? "기록없음"}</div>`;
      },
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
    series: groups.map((group, index) => ({
      name: group.name,
      type: "custom" as const,
      clip: true,
      z: index ? 2 : 3,
      encode: { x: [1, 2], y: 0 },
      itemStyle: { color: group.color, opacity: group.opacity },
      renderItem: rectRenderer(0.6) as never,
      data: spans
        .filter((span) => (span.point.step === activeStep ? 0 : 1) === index)
        .map((span) => ({ value: [span.row, span.start, span.end], span })),
    })),
  };
}
