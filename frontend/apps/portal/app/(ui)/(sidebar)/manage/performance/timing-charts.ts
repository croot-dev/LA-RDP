import dayjs from "dayjs";
import type { EChartsOption } from "echarts";

import type { JobStageTimings, StageTiming, TimingPoint } from "@/lib/api/performance";
import { ECHARTS_THEME } from "@/lib/charts/theme";

import {
  duration,
  isOpen,
  seconds,
  STAGE_STATUS_LABEL,
  stageLabel,
  type StepStats,
} from "./timing-stats";

/**
 * 화면 공통 색 규칙.
 *
 * @remarks
 * - 보통 값(단일 작업 · 중앙값 · P95 이내 실행 · 보고 있는 step): `primary`
 * - 꼬리(P95 · P95 초과 실행): `attention`. 실패색(`destructive`)은 실패에만 사용
 * - 맥락(다른 step · 미확정 값): `mutedForeground`
 * - 작업 구분: `categorical`. 작업 비교에서만 사용
 */
const NORMAL_COLOR = ECHARTS_THEME.primary;
const TAIL_COLOR = ECHARTS_THEME.attention;
const CONTEXT_COLOR = ECHARTS_THEME.mutedForeground;

/** 색과 범례를 주는 작업 수. 범주 색이 이 수뿐이라 그 뒤 작업은 회색 선으로 표시. */
export const COLORED_JOBS = ECHARTS_THEME.categorical.length;

/** 작업 순번의 계열 색. {@link COLORED_JOBS} 번째부터는 회색. */
export function jobColor(index: number): string {
  return ECHARTS_THEME.categorical[index] ?? CONTEXT_COLOR;
}

const resolvedVars = new Map<"light" | "dark", Map<string, string>>();

/**
 * 옵션 안의 CSS 변수 색을 현재 테마의 실제 값으로 치환한 사본.
 *
 * @remarks
 * canvas renderer 는 `var(--x)` 를 해석하지 못해 색이 기본값으로 그려지기 때문. 해석한 값은
 * 테마별로 캐시. `point` · `span` 은 화면 데이터라 그대로 유지.
 *
 * @param theme - 현재 테마. 캐시 구분 키라 테마 전환 시 새 값으로 다시 해석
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
          key === "point" || key === "span" ? [key, item] : [key, walk(item)],
        ),
      );
    }
    return value;
  };
  return walk(option) as T;
}

export function jobName(job: { job_id: number; title: string }): string {
  return `#${job.job_id} ${job.title}`;
}

const TOOLTIP = {
  confine: true,
  backgroundColor: ECHARTS_THEME.card,
  borderColor: ECHARTS_THEME.border,
  textStyle: { color: ECHARTS_THEME.foreground },
} as const;

const AXIS_LABEL = { color: ECHARTS_THEME.mutedForeground };
const SPLIT_LINE = { lineStyle: { color: ECHARTS_THEME.border } };

export function escapeHtml(value: unknown): string {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char] ?? char,
  );
}

function time(value: string | null | undefined): string {
  return value ? dayjs(value).format("MM-DD HH:mm:ss") : "—";
}

/** 시간이 없는 단계의 축 표기. 0 으로 그리지 않고 이유를 축에 표시. */
function missingNote(stage: StageTiming): string {
  if (stage.status === "not_run") return "실행 없음";
  if (stage.status === "adopted") return "기존 결과 채택";
  if (stage.status === "standby") return "검수 대기";
  if (stage.status === "running") return "대기열 대기";
  return "미수집";
}

/** 카테고리 한 칸 전체를 음영으로 잡는 axis 포인터. 점이 아니라 칸 단위로 hover · 선택. */
const BAND = { type: "shadow" } as const;

/** axis 툴팁 params 에서 지금 칸의 카테고리 값. */
function axisValueOf(params: unknown): string | undefined {
  const first = (Array.isArray(params) ? params[0] : params) as { axisValue?: unknown } | undefined;
  return typeof first?.axisValue === "string" ? first.axisValue : undefined;
}

/** 툴팁에 한 번에 나열하는 작업 수. 넘으면 `외 n개` 로 줄임. */
const TOOLTIP_ROWS = 5;

/** 한 칸에 여러 작업의 값을 나열하는 툴팁. 계열 색 점으로 범례와 연결. */
function bandTooltip(title: string, rows: { color: string; name: string; value: string }[]) {
  const shown = rows
    .slice(0, TOOLTIP_ROWS)
    .map(
      (row) =>
        `<div style="display:flex;justify-content:space-between;gap:16px"><span><span style="display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:${row.color}"></span>${escapeHtml(row.name)}</span><span style="font-variant-numeric:tabular-nums">${escapeHtml(row.value)}</span></div>`,
    );
  const rest = rows.length - shown.length;
  return `<div style="max-width:420px;line-height:1.6"><b>${escapeHtml(title)}</b>${shown.join("")}${rest > 0 ? `<div style="opacity:.7">외 ${rest}개</div>` : ""}</div>`;
}

/** 단계 하나의 상세 툴팁. `job` 이 있으면 작업 이름과 계열 색을 머리에 표시. */
function stageTooltip(stage: StageTiming, job?: { name: string; color: string }): string {
  const chunk =
    stage.stage_id === "semantic" ? (stage.chunk_count?.toLocaleString() ?? "미수집") : "해당 없음";
  const open = isOpen(stage) ? " (진행 중, 미확정)" : "";
  const head = job
    ? `<span style="display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:${job.color}"></span><b>${escapeHtml(job.name)}</b><br/>`
    : "";
  return `<div style="max-width:420px;line-height:1.6">${head}<b>${escapeHtml(stageLabel(stage.stage_id))}</b> · ${STAGE_STATUS_LABEL[stage.status] ?? stage.status}<br/>
    시작: ${time(stage.started_at)}<br/>종료: ${time(stage.ended_at)}<br/>
    처리 시간: ${stage.processing_ms === null ? missingNote(stage) : `${duration(stage.processing_ms)}${open}`}<br/>
    Chunk 수: ${chunk}<br/>run: ${stage.runs.toLocaleString()} · 시도 ${stage.attempts.toLocaleString()}</div>`;
}

/**
 * 단계별 처리 시간 선 그래프. 작업마다 선 하나.
 *
 * @remarks
 * 선은 확정값(끝난 단계)만 잇고 시간이 없는 단계에서 끊김. 실행 중인 단계는 별도 계열의 속이 빈
 * 점으로만 표시해 확정값과 같은 선으로 비교하지 않음. 작업이 하나면 점마다 값을 표시하고 가장 긴
 * 단계를 강조. 여럿이면 값 표시 없이 앞 {@link COLORED_JOBS}개만 색과 범례를 줌.
 *
 * @param hoveredJob - 마우스가 올라간 점의 작업 순번. 있으면 칸 목록 대신 그 작업의 툴팁 표시.
 *   툴팁을 그릴 때마다 호출하므로 최신 값을 반환하는 함수로 전달
 */
export function stageLineOption(
  jobs: JobStageTimings[],
  hoveredJob: () => number | null = () => null,
): EChartsOption {
  const many = jobs.length > 1;
  const stageIds = jobs[0]?.stages.map((stage) => stage.stage_id) ?? [];
  const final = (stage: StageTiming) =>
    stage.processing_ms !== null && !isOpen(stage) ? stage.processing_ms : null;
  const single = jobs[0];
  const longest = single && !many ? Math.max(...single.stages.map((s) => final(s) ?? -1)) : -1;

  const lines = jobs.map((job, index) => {
    // 작업 하나면 구분할 대상이 없어 보통 값 색.
    const color = many ? jobColor(index) : NORMAL_COLOR;
    const muted = index >= COLORED_JOBS;
    return {
      name: jobName(job),
      type: "line" as const,
      connectNulls: false,
      // 점이 클릭 대상이라 선보다 넉넉하게.
      symbolSize: many ? 12 : 10,
      lineStyle: { width: muted ? 1 : 2, color, opacity: muted ? 0.5 : 1 },
      itemStyle: { color, opacity: muted ? 0.5 : 1 },
      z: muted ? 1 : 2,
      // 선 위에 올리면 그 작업만 남기고 흐리게. 회색 선도 하나씩 구분 가능.
      emphasis: { focus: "series" as const, scale: 1.4, lineStyle: { width: 2.5, opacity: 1 } },
      data: job.stages.map((stage) => {
        const value = final(stage);
        if (value === null) return null;
        return {
          value: value / 1000,
          ...(many
            ? {}
            : {
                symbolSize: value === longest ? 14 : 10,
                label: {
                  show: true,
                  position: "top" as const,
                  color: ECHARTS_THEME.foreground,
                  fontWeight: value === longest ? ("bold" as const) : ("normal" as const),
                  formatter: () => duration(value),
                },
              }),
        };
      }),
    };
  });
  const running = jobs.flatMap((job) =>
    job.stages.flatMap((stage, position) => {
      const value = stage.processing_ms;
      return isOpen(stage) && value !== null
        ? [
            {
              value: [position, value / 1000],
              jobId: job.job_id,
              label: {
                show: !many,
                position: "top" as const,
                color: ECHARTS_THEME.mutedForeground,
                formatter: () => `${STAGE_STATUS_LABEL[stage.status]} ${duration(value)}`,
              },
            },
          ]
        : [];
    }),
  );
  const OPEN_SERIES = "실행 중(미확정)";

  return {
    animation: false,
    aria: { enabled: true },
    // containLabel 은 축 이름 자리를 잡지 않아 범례는 위, 아래 여백은 x 축 이름용.
    grid: { left: 16, right: 24, top: 40, bottom: 32, containLabel: true },
    legend: {
      show: many || running.length > 0,
      type: "scroll",
      top: 0,
      textStyle: AXIS_LABEL,
      data: [
        ...lines.slice(0, many ? COLORED_JOBS : 0).map((line) => line.name),
        ...(running.length ? [OPEN_SERIES] : []),
      ],
    },
    tooltip: {
      ...TOOLTIP,
      trigger: "axis",
      axisPointer: BAND,
      formatter: (params) => {
        const stageId = axisValueOf(params);
        if (!stageId) return "";
        if (!many) {
          const stage = single?.stages.find((item) => item.stage_id === stageId);
          return stage && single ? stageTooltip(stage) : "";
        }
        const hovered = hoveredJob();
        const job = hovered === null ? undefined : jobs[hovered];
        const stage = job?.stages.find((item) => item.stage_id === stageId);
        if (job && hovered !== null && stage) {
          return stageTooltip(stage, { name: jobName(job), color: jobColor(hovered) });
        }
        const rows = jobs
          .map((job, index) => ({
            job,
            index,
            stage: job.stages.find((item) => item.stage_id === stageId),
          }))
          .filter((row): row is { job: JobStageTimings; index: number; stage: StageTiming } =>
            Boolean(row.stage),
          )
          .sort((a, b) => (b.stage.processing_ms ?? -1) - (a.stage.processing_ms ?? -1));
        return bandTooltip(
          `${stageLabel(stageId)} · 처리 시간`,
          rows.map(({ job, index, stage }) => ({
            color: jobColor(index),
            name: jobName(job),
            value:
              stage.processing_ms === null
                ? missingNote(stage)
                : `${duration(stage.processing_ms)}${isOpen(stage) ? " (진행 중)" : ""}`,
          })),
        );
      },
    },
    xAxis: {
      type: "category",
      name: "실행 순서",
      nameLocation: "middle",
      nameGap: 44,
      data: stageIds,
      axisLabel: {
        ...AXIS_LABEL,
        interval: 0,
        formatter: (value: string) => {
          const stage = !many ? single?.stages.find((item) => item.stage_id === value) : undefined;
          const note = stage && stage.processing_ms === null ? `\n(${missingNote(stage)})` : "";
          return `${stageLabel(value)}${note}`;
        },
      },
    },
    yAxis: {
      type: "value",
      name: "처리 시간(초)",
      min: 0,
      axisLabel: AXIS_LABEL,
      splitLine: SPLIT_LINE,
    },
    series: [
      ...lines,
      {
        name: OPEN_SERIES,
        type: "scatter",
        symbol: "emptyCircle",
        symbolSize: 11,
        itemStyle: { color: CONTEXT_COLOR },
        data: running,
      },
    ],
  };
}

/**
 * step 별 처리 시간. 막대가 중앙값, 선이 P95.
 *
 * @remarks
 * 둘을 한 축에 겹쳐 보통 걸리는 시간과 꼬리를 함께 비교. 막대에 비해 선이 높이 뜬 step 이
 * 가끔 크게 느려지는 step. 값은 선택한 작업의 실행 기록을 합쳐 계산.
 */
export function stepComboOption(stats: StepStats[], unitLabel: string): EChartsOption {
  return {
    animation: false,
    aria: { enabled: true },
    grid: { left: 16, right: 24, top: 40, bottom: 16, containLabel: true },
    legend: { top: 0, textStyle: AXIS_LABEL, data: ["중앙값", "P95"] },
    tooltip: {
      ...TOOLTIP,
      trigger: "axis",
      axisPointer: BAND,
      formatter: (params) => {
        const step = axisValueOf(params);
        const item = stats.find((entry) => entry.step === step);
        return item
          ? `<b>${escapeHtml(item.step)}</b><br/>${unitLabel}: ${item.units.toLocaleString()} · 실행: ${item.executions.toLocaleString()}<br/>중앙값: ${seconds(item.median)}<br/>P95: ${seconds(item.p95)}<br/>최대: ${seconds(item.max)}`
          : "";
      },
    },
    xAxis: {
      type: "category",
      data: stats.map((item) => item.step),
      axisLabel: { ...AXIS_LABEL, interval: 0, rotate: stats.length > 6 ? 30 : 0 },
    },
    yAxis: {
      type: "value",
      name: `${unitLabel} 처리 시간(초)`,
      min: 0,
      axisLabel: AXIS_LABEL,
      splitLine: SPLIT_LINE,
    },
    series: [
      {
        name: "중앙값",
        type: "bar",
        barMaxWidth: 32,
        itemStyle: { color: NORMAL_COLOR, borderRadius: [4, 4, 0, 0] },
        label: {
          show: stats.length <= 12,
          position: "inside",
          color: ECHARTS_THEME.card,
          formatter: (params: { value?: unknown }) =>
            typeof params.value === "number" && params.value > 0
              ? seconds(params.value * 1000)
              : "",
        },
        data: stats.map((item) => item.median / 1000),
      },
      {
        name: "P95",
        type: "line",
        symbolSize: 8,
        z: 3,
        lineStyle: { width: 2, color: TAIL_COLOR },
        itemStyle: { color: TAIL_COLOR, borderColor: ECHARTS_THEME.card, borderWidth: 2 },
        label: {
          show: stats.length <= 12,
          position: "top",
          color: ECHARTS_THEME.foreground,
          formatter: (params: { value?: unknown }) =>
            typeof params.value === "number" ? seconds(params.value * 1000) : "",
        },
        data: stats.map((item) => item.p95 / 1000),
      },
    ],
  };
}

/**
 * 시작 시각 × 처리 시간 산점도. 점 하나가 실행 한 건.
 *
 * @remarks
 * x 는 그 run 의 첫 step 시작부터 이 실행이 시작되기까지의 초. 여러 run 을 같은 축에 겹쳐
 * run 안에서 뒤로 갈수록 느려지는지, 특정 구간에 몰려 느린지를 봄. 시작 시각이 없는 실행은 제외.
 *
 * @param offsetOf - 실행의 x 값(초). 계산할 수 없으면 `null`
 * @param selected - 강조할 실행의 키
 */
export function startScatterOption(
  points: TimingPoint[],
  offsetOf: (point: TimingPoint) => number | null,
  p95: number,
  selected: string | null,
  keyOf: (point: TimingPoint) => string,
  describe: (point: TimingPoint) => string,
): EChartsOption {
  const normal: object[] = [];
  const slow: object[] = [];
  for (const point of points) {
    const offset = offsetOf(point);
    if (offset === null) continue;
    const isSelected = selected === keyOf(point);
    const datum = {
      value: [offset, point.duration_ms / 1000],
      point,
      symbolSize: isSelected ? 16 : 8,
      itemStyle: isSelected
        ? { borderColor: ECHARTS_THEME.foreground, borderWidth: 2 }
        : { borderColor: ECHARTS_THEME.card, borderWidth: 1 },
    };
    (point.duration_ms > p95 ? slow : normal).push(datum);
  }
  return {
    animation: false,
    aria: { enabled: true },
    grid: { left: 16, right: 32, top: 40, bottom: 32, containLabel: true },
    legend: { top: 0, textStyle: AXIS_LABEL },
    tooltip: {
      ...TOOLTIP,
      trigger: "item",
      formatter: (params) => {
        const data = (params as { data?: { point?: TimingPoint; value?: number[] } }).data;
        return data?.point
          ? `${describe(data.point)}<div style="opacity:.7">run 시작 후 ${duration((data.value?.[0] ?? 0) * 1000)}에 시작</div>`
          : "";
      },
    },
    xAxis: {
      type: "value",
      name: "run 시작 후 경과(초)",
      nameLocation: "middle",
      nameGap: 28,
      min: 0,
      axisLabel: AXIS_LABEL,
      splitLine: SPLIT_LINE,
    },
    yAxis: {
      type: "value",
      name: "처리 시간(초)",
      min: 0,
      axisLabel: AXIS_LABEL,
      splitLine: SPLIT_LINE,
    },
    series: [
      {
        name: "실행",
        type: "scatter",
        large: points.length > 5000,
        itemStyle: { color: NORMAL_COLOR, opacity: 0.75 },
        data: normal,
        markLine: {
          silent: true,
          symbol: "none",
          lineStyle: { color: TAIL_COLOR, type: "dashed", width: 2 },
          label: { formatter: `P95 ${seconds(p95)}`, color: ECHARTS_THEME.foreground },
          data: [{ yAxis: p95 / 1000 }],
        },
      },
      {
        name: "P95 초과",
        type: "scatter",
        itemStyle: { color: TAIL_COLOR },
        data: slow,
      },
    ],
  };
}

/** 타임라인 막대 하나. 시각은 run 의 첫 step 시작 기준 초. */
export type TimelineSpan = { row: number; start: number; end: number; point: TimingPoint };

/** 타임라인에서 한 화면에 보이는 행 수. 넘으면 세로 스크롤(dataZoom). */
export const TIMELINE_ROWS = 30;

/**
 * run 하나의 타임라인. 행이 Chunk(또는 문서), 막대가 step 실행 한 건.
 *
 * @remarks
 * 색은 보고 있는 step 기준. 그 step 의 실행은 보통 값 색, P95 초과는 꼬리 색, 다른 step 은
 * 회색으로 배치해 순서 맥락만 표시. step 이름은 툴팁에 표시.
 *
 * @param rows - y 축 행 이름. 위에서부터
 * @param activeStep - 강조할 step
 * @param p95 - `activeStep` 의 P95(ms). 이를 넘는 실행을 꼬리 색으로 표시
 * @param selected - 테두리로 표시할 실행의 키
 */
export function timelineOption(
  rows: string[],
  spans: TimelineSpan[],
  activeStep: string,
  p95: number,
  selected: string | null,
  keyOf: (point: TimingPoint) => string,
): EChartsOption {
  const scroll = rows.length > TIMELINE_ROWS;
  const groups = [
    { name: activeStep, color: NORMAL_COLOR, opacity: 1, z: 3 },
    { name: "P95 초과", color: TAIL_COLOR, opacity: 1, z: 4 },
    { name: "다른 step", color: CONTEXT_COLOR, opacity: 0.4, z: 2 },
  ];
  const groupOf = (span: TimelineSpan) =>
    span.point.step !== activeStep ? 2 : span.point.duration_ms > p95 ? 1 : 0;
  return {
    animation: false,
    aria: { enabled: true },
    grid: { left: 16, right: scroll ? 40 : 24, top: 40, bottom: 32, containLabel: true },
    legend: { top: 0, textStyle: AXIS_LABEL, data: groups.map((group) => group.name) },
    tooltip: {
      ...TOOLTIP,
      trigger: "item",
      formatter: (params) => {
        const span = (params as { data?: { span?: TimelineSpan } }).data?.span;
        return span
          ? `<div style="line-height:1.6"><b>${escapeHtml(rows[span.row])}</b> · ${escapeHtml(span.point.step)}<br/>
            처리 시간: ${seconds(span.point.duration_ms)}<br/>
            run 시작 후 ${duration(span.start * 1000)} ~ ${duration(span.end * 1000)}</div>`
          : "";
      },
    },
    xAxis: {
      type: "value",
      name: "run 시작 후 경과(초)",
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
    dataZoom: scroll
      ? [
          {
            type: "slider",
            yAxisIndex: 0,
            right: 8,
            width: 14,
            startValue: 0,
            endValue: TIMELINE_ROWS - 1,
            showDetail: false,
          },
          { type: "inside", yAxisIndex: 0, zoomOnMouseWheel: false, moveOnMouseWheel: true },
        ]
      : [],
    series: groups.map((group, index) => ({
      name: group.name,
      type: "custom" as const,
      clip: true,
      z: group.z,
      encode: { x: [1, 2], y: 0 },
      // 같은 행에서 이어지는 step 막대의 경계를 면 색 테두리로 구분.
      itemStyle: {
        color: group.color,
        opacity: group.opacity,
        borderColor: ECHARTS_THEME.card,
        borderWidth: 1,
      },
      renderItem: (_params: unknown, api: unknown) => {
        const tools = api as {
          value: (dimension: number) => number;
          coord: (point: number[]) => number[];
          size: (point: number[]) => number[];
          style: () => Record<string, unknown>;
        };
        const row = tools.value(0);
        const [x0, y] = tools.coord([tools.value(1), row]);
        const [x1] = tools.coord([tools.value(2), row]);
        const height = tools.size([0, 1])[1] * 0.6;
        return {
          type: "rect",
          shape: { x: x0, y: y - height / 2, width: Math.max(x1 - x0, 2), height },
          style: tools.style(),
        };
      },
      data: spans
        .filter((span) => groupOf(span) === index)
        .map((span) => ({
          value: [span.row, span.start, span.end],
          span,
          itemStyle:
            selected === keyOf(span.point)
              ? { borderColor: ECHARTS_THEME.foreground, borderWidth: 2 }
              : undefined,
        })),
    })),
  };
}
