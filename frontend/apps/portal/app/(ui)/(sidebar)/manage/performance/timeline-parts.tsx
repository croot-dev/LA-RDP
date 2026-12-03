"use client";

import dayjs from "dayjs";
import { CustomChart } from "echarts/charts";
import { DataZoomComponent, LegendComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { ReactNode } from "react";

import { EChart } from "@/components/ardp/echarts";
import { TableCell } from "@/components/ui/table";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import type { TimelineAttempt, TimelineDocument, TimelineRun } from "@/lib/api/performance";
import { echarts } from "@/lib/charts/echarts";

import {
  barStyle,
  escapeHtml,
  ganttOption,
  type GanttBar,
  type GanttRow,
  resolveCssVars,
  VISIBLE_ROWS,
} from "./timing-charts";
import {
  attemptBars,
  duration,
  SEGMENTS,
  type SegmentKind,
  STAGE_ORDER,
  stageLabel,
} from "./timing-stats";

echarts.use([CustomChart, DataZoomComponent, LegendComponent, CanvasRenderer]);

const ROW_HEIGHT = 26;

/** 표 · 차트의 구간 열 순서. 시도 안에서 일어나는 순서와 같음. */
export const SEGMENT_COLUMNS = [
  ["queue_ms", "queue"],
  ["inner_ms", "inner"],
  ["steps_ms", "steps"],
  ["tail_ms", "tail"],
  ["failed_ms", "failed"],
] as const;

/** run 의 줄 이름. 패키지는 모듈이 둘이라 모듈 이름을 붙이고, 검수 대기 가능 run 은 `*`. */
export const runLabel = (run: TimelineRun) =>
  `${stageLabel(run.lane)}${run.lane === "package" ? ` · ${run.module_nm}` : ""}${run.reviewable ? " *" : ""}`;

export const clock = (value: string | number | null | undefined) =>
  value == null ? "—" : dayjs(value).format("MM-DD HH:mm:ss");

function tipHtml(title: string, lines: [string, string][], note?: string | null) {
  return `<div style="max-width:360px;font-size:11px;line-height:1.55;white-space:normal">
    <div style="font-size:12px;font-weight:600;margin-bottom:2px;overflow-wrap:anywhere">${escapeHtml(title)}</div>
    ${lines.map(([key, value]) => `<div><span style="opacity:.65">${escapeHtml(key)}</span> ${escapeHtml(value)}</div>`).join("")}
    ${note ? `<div style="margin-top:4px;opacity:.75;overflow-wrap:anywhere">${escapeHtml(note)}</div>` : ""}</div>`;
}

/**
 * 시도 하나의 막대들. 툴팁에 구간 · 실제 시각 · 실패 사유.
 *
 * @param origin - 미지정 시 실제 시각. 지정 시 이 시각부터의 경과(ms)로 옮김
 */
export function barsOf(
  run: TimelineRun,
  attempt: TimelineAttempt,
  row: number,
  now: number,
  title: string,
  origin?: number,
): GanttBar[] {
  return attemptBars(attempt, now).map((bar) => ({
    ...bar,
    start: bar.start - (origin ?? 0),
    end: bar.end - (origin ?? 0),
    row,
    ...barStyle(bar.kind, run.lane),
    summaryGroup: stageLabel(run.lane),
    summaryKind: SEGMENTS[bar.kind].label,
    tip: tipHtml(
      `${title} · ${SEGMENTS[bar.kind].label} ${duration(bar.end - bar.start)}`,
      [
        ["구간", `${clock(bar.start)} ~ ${clock(bar.end)}`],
        ["단계", `${runLabel(run)} · 시도 ${attempt.attempt_seq} · ${attempt.status}`],
      ],
      bar.kind === "failed"
        ? attempt.reason
        : bar.kind === "queue" && run.reviewable
          ? "검수 대기(STANDBY)가 포함됐을 수 있음. 승인 시각 미기록"
          : SEGMENTS[bar.kind].note,
    ),
  }));
}

/** 문서에서 가장 긴 구간 하나. 소거의 첫 후보. */
export function largestPart(document: TimelineDocument): { label: string; ms: number } | null {
  let best: { label: string; ms: number } | null = null;
  for (const run of document.runs)
    for (const attempt of run.attempts)
      for (const [key, kind] of SEGMENT_COLUMNS) {
        const ms = attempt.segments[key] ?? 0;
        if (!best || ms > best.ms)
          best = { label: `${stageLabel(run.lane)} ${SEGMENTS[kind as SegmentKind].label}`, ms };
      }
  return best && best.ms > 0 ? best : null;
}

/** @param context - 참이면 `같은 시간 다른 run` 의 얇은 막대 안내를 덧붙임 */
export function Legend({ context = false }: { context?: boolean }) {
  return (
    <ul className="text-muted-foreground flex flex-wrap gap-x-4 gap-y-1 text-xs">
      {context && (
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className="inline-block h-1 w-4 rounded-sm"
            style={{ backgroundColor: barStyle("steps", "extract").color, opacity: 0.5 }}
          />
          같은 시간 다른 run (얇고 흐린 막대)
        </li>
      )}
      {SEGMENT_COLUMNS.filter(([, kind]) => kind !== "steps").map(([, kind]) => {
        const style = barStyle(kind, "extract");
        return (
          <li key={kind} className="flex items-center gap-1.5" title={SEGMENTS[kind].note}>
            <span
              aria-hidden="true"
              className="inline-block h-2.5 w-4 rounded-sm"
              style={{ backgroundColor: style.color, opacity: style.opacity }}
            />
            {SEGMENTS[kind].label}
          </li>
        );
      })}
      {STAGE_ORDER.map((lane) => {
        const style = barStyle("steps", lane);
        return (
          <li key={lane} className="flex items-center gap-1.5" title={SEGMENTS.steps.note}>
            <span
              aria-hidden="true"
              className="inline-block h-2.5 w-4 rounded-sm"
              style={{ backgroundColor: style.color, opacity: style.opacity }}
            />
            {stageLabel(lane)} 처리
          </li>
        );
      })}
      <li className="flex items-center gap-1.5" title="단계가 지정되지 않은 작업 단위 처리">
        <span
          aria-hidden="true"
          className="inline-block h-2.5 w-4 rounded-sm"
          style={{ backgroundColor: barStyle("steps", "other").color }}
        />
        기타 처리
      </li>
    </ul>
  );
}

/** {@link Gantt} 의 props. */
export interface GanttProps {
  rows: GanttRow[];
  bars: GanttBar[];
  /** 막대 시각이 경과(ms)인가. {@link ganttOption} 의 `relative`. */
  relative?: boolean;
  /** 마우스를 올린 막대가 속한 행의 전체 구간을 툴팁에 표시. */
  rowTooltip?: "summary" | "details";
  /** 행(막대 · 라벨) 클릭. 인자는 행 `key`. */
  onRow?: (key: string) => void;
}

export function Gantt({ rows, bars, relative = false, rowTooltip, onRow }: GanttProps) {
  const { dark } = useGraphPreferences();
  return (
    <EChart
      option={resolveCssVars(
        ganttOption(rows, bars, relative, rowTooltip),
        dark ? "dark" : "light",
      )}
      height={Math.min(rows.length, VISIBLE_ROWS) * ROW_HEIGHT + 50}
      renderer="canvas"
      onEvents={{
        click: (event) => {
          if (!onRow) return;
          if (event.componentType === "yAxis") return onRow(String(event.value));
          const row = (event.value as number[] | undefined)?.[0];
          if (row != null && rows[row]) onRow(rows[row].key);
        },
      }}
    />
  );
}

export function Ms({ value, className }: { value: number | null | undefined; className?: string }) {
  return (
    <TableCell className={`whitespace-nowrap text-right tabular-nums ${className ?? ""}`}>
      {value ? duration(value) : "—"}
    </TableCell>
  );
}

export function Section({
  title,
  note,
  children,
}: {
  title: string;
  note?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="bg-card min-w-0 space-y-3 rounded-xl border p-5">
      <div className="space-y-1">
        <h2 className="font-semibold">{title}</h2>
        {note && <p className="text-muted-foreground text-xs">{note}</p>}
      </div>
      {children}
    </section>
  );
}
