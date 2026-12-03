"use client";

import { useQuery } from "@tanstack/react-query";
import type { EChartsOption } from "echarts";
import { ArrowDown, ArrowUp, ArrowUpDown, X } from "lucide-react";
import Link from "next/link";
import { useState, type CSSProperties } from "react";

import { EChart } from "@/components/ardp/echarts";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import type { TimingJob } from "@/lib/api/performance";
import { ECHARTS_THEME } from "@/lib/charts/theme";
import { stageComparisonQueryOptions } from "@/lib/queries/performance";

import { optionText } from "./job-labels";
import { escapeHtml, resolveCssVars } from "./timing-charts";
import { duration, STAGE_ORDER, stageLabel } from "./timing-stats";

/** 한 번에 비교하는 작업 수. URL `compare_jobs` 의 상한. */
export const MAX_COMPARE_JOBS = 10;

const PALETTE = ECHARTS_THEME.categorical;

/** 작업 순번의 색. 선택 상한(10)과 범주 색 수가 같아 작업마다 다른 색. */
const colorOf = (index: number) => PALETTE[index % PALETTE.length];

/** 칩 · 표의 작업 표식. */
const swatch = (index: number): CSSProperties => ({ backgroundColor: colorOf(index) });

/** 툴팁 HTML 용 {@link swatch}. */
const swatchCss = (index: number) => `background:${colorOf(index)}`;

/** 시간 축 눈금 간격 후보(초). 기본 눈금은 `33분 20초` 같은 값이 나와 읽기 어렵기 때문. */
const TIME_STEPS = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600];

/** 선형 축에서 5칸 안팎이 되는 가장 작은 간격의 눈금(ms). 값이 없으면 기본 눈금. */
function timeTicks(values: number[]) {
  const max = Math.max(0, ...values) / 1000;
  if (!max) return {};
  const interval = TIME_STEPS.find((step) => max / step <= 5) ?? TIME_STEPS.at(-1)!;
  return { interval: interval * 1000, max: Math.ceil(max / interval) * interval * 1000 };
}

/** 표 정렬 기준. `job` 은 작업 번호, `files` 는 문서 수, 그 밖은 Stage 처리시간. */
type SortKey = "job" | "files" | string;

/** {@link JobStageCompare} 의 props. */
export interface JobStageCompareProps {
  /** 그래프에 표시할 작업. 1개 이상일 때 조회. */
  jobs: TimingJob[];
  href: (id: number) => string;
  onRemove: (id: number) => void;
  onClear: () => void;
}

/**
 * 선택한 작업들의 단계 처리시간 비교. 작업마다 색이 같은 칩 · 막대 · 표 행.
 *
 * @remarks
 * 값은 대기를 뺀 단계 처리시간(`processing_ms`). 문서 수 · 내용 · 옵션이 다르면 성능 차이로 단정
 * 불가라, 원인은 작업 · 문서 타임라인이나 같은 문서 비교에서 확인.
 */
export function JobStageCompare({ jobs, href, onRemove, onClear }: JobStageCompareProps) {
  const { dark } = useGraphPreferences();
  const ids = jobs.map((job) => job.job_id).sort((a, b) => a - b);
  const query = useQuery(stageComparisonQueryOptions(ids));
  const data = query.data?.jobs ?? [];
  const processing = (jobId: number, stageId: string) =>
    data.find((job) => job.job_id === jobId)?.stages.find((s) => s.stage_id === stageId)
      ?.processing_ms ?? null;
  const stages = STAGE_ORDER.filter((id) => jobs.some((job) => processing(job.job_id, id)));
  const [view, setView] = useState<"bar" | "line">("line");
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean } | null>(null);
  const values = jobs.flatMap((job) =>
    stages
      .map((id) => processing(job.job_id, id))
      .filter((value): value is number => value != null && value > 0),
  );
  // 값이 없는 칸은 방향과 무관하게 아래.
  const sortValue = (job: TimingJob, key: SortKey) =>
    key === "job" ? job.job_id : key === "files" ? job.file_count : processing(job.job_id, key);
  const rows = jobs
    .map((job, index) => ({ job, index }))
    .sort((a, b) => {
      if (!sort) return 0;
      const x = sortValue(a.job, sort.key);
      const y = sortValue(b.job, sort.key);
      if (x == null || y == null) return (x == null ? 1 : 0) - (y == null ? 1 : 0);
      return sort.desc ? y - x : x - y;
    });
  // 같은 열을 누르면 내림차순 → 오름차순 → 해제.
  const toggleSort = (key: SortKey) =>
    setSort((current) =>
      current?.key !== key ? { key, desc: true } : current.desc ? { key, desc: false } : null,
    );
  const sortHead = (key: SortKey, label: string, className?: string) => {
    const active = sort?.key === key;
    const Icon = !active ? ArrowUpDown : sort.desc ? ArrowDown : ArrowUp;
    return (
      <TableHead
        key={key}
        className={className}
        aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}
      >
        <button
          type="button"
          className="hover:text-foreground inline-flex items-center gap-1"
          onClick={() => toggleSort(key)}
        >
          {label}
          <Icon aria-hidden="true" className={active ? "size-3.5" : "size-3.5 opacity-40"} />
        </button>
      </TableHead>
    );
  };
  const option: EChartsOption = {
    animation: false,
    aria: { enabled: true },
    // 범례는 색 안내만. 클릭으로 계열을 숨기면 비교 대상이 말없이 빠짐.
    legend: {
      top: 0,
      type: "scroll",
      selectedMode: false,
      textStyle: { color: ECHARTS_THEME.mutedForeground },
    },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "none" },
      confine: true,
      // 보고 있는 단계의 막대를 가리지 않게 그 칸 옆에 배치. 짧은 막대가 툴팁에 덮여 사라져
      // 보이기 때문. 칸이 왼쪽 절반이면 오른쪽, 아니면 왼쪽.
      position: (
        point: number[],
        _params: unknown,
        _dom: unknown,
        _rect: unknown,
        size: { contentSize: number[]; viewSize: number[] },
      ) => {
        const [width] = size.viewSize;
        const half = width / Math.max(stages.length, 1) / 2;
        return point[0] < width / 2
          ? [point[0] + half, 40]
          : [point[0] - half - size.contentSize[0], 40];
      },
      formatter: (raw: unknown) => {
        const stageId = (raw as { axisValue: string }[])[0]?.axisValue ?? "";
        const lines = jobs.map((job, index) => {
          const value = processing(job.job_id, stageId);
          return `<div><span style="display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;${swatchCss(index)}"></span>#${job.job_id} ${escapeHtml(duration(value))}</div>`;
        });
        return `<div style="font-size:11px;line-height:1.6"><b>${escapeHtml(stageLabel(stageId))}</b>${lines.join("")}</div>`;
      },
    },
    xAxis: {
      type: "category",
      data: stages,
      axisLabel: { color: ECHARTS_THEME.mutedForeground, formatter: stageLabel },
    },
    yAxis: {
      type: "value",
      min: 0,
      ...timeTicks(values),
      axisLabel: {
        color: ECHARTS_THEME.mutedForeground,
        formatter: (value: number) => duration(value),
      },
      splitLine: { lineStyle: { color: ECHARTS_THEME.border } },
    },
    series: jobs.map((job, index) => {
      const color = colorOf(index);
      const data = stages.map((stageId) => processing(job.job_id, stageId) || null);
      // hover 강조로 색이 바뀌면 다른 작업과 색 대응이 흐려져 강조는 끔.
      return view === "bar"
        ? {
            type: "bar" as const,
            name: `#${job.job_id} ${job.title}`,
            barMaxWidth: 22,
            emphasis: { disabled: true },
            itemStyle: {
              color,
              borderRadius: [3, 3, 0, 0],
            },
            data,
          }
        : {
            type: "line" as const,
            name: `#${job.job_id} ${job.title}`,
            symbol: "circle",
            symbolSize: 9,
            emphasis: { disabled: true },
            lineStyle: { color, width: 1 },
            itemStyle: { color },
            data,
          };
    }),
  };

  return (
    <section
      className="bg-card min-w-0 space-y-4 rounded-xl border p-5"
      aria-label="작업별 단계 처리 시간"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="mr-2 font-semibold">작업별 단계 처리 시간</h2>
        {jobs.map((job, index) => (
          <span
            key={job.job_id}
            className="bg-muted/60 inline-flex max-w-64 items-center gap-1.5 rounded-full border py-0.5 pl-2 pr-1 text-xs"
          >
            <span
              aria-hidden="true"
              className="size-2.5 shrink-0 rounded-sm"
              style={swatch(index)}
            />
            <span className="truncate" title={job.title}>
              #{job.job_id} {job.title}
            </span>
            <button
              type="button"
              className="hover:bg-muted rounded-full p-0.5"
              aria-label={`#${job.job_id} 비교에서 빼기`}
              onClick={() => onRemove(job.job_id)}
            >
              <X aria-hidden="true" className="size-3" />
            </button>
          </span>
        ))}
        <Button size="sm" variant="ghost" onClick={onClear}>
          모두 해제
        </Button>
      </div>

      {jobs.length < 1 ? (
        <p className="text-muted-foreground text-sm">작업 목록에서 작업을 선택해 주세요.</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <ButtonGroup aria-label="차트 형태">
              <Button
                size="sm"
                variant={view === "line" ? "default" : "outline"}
                onClick={() => setView("line")}
              >
                선
              </Button>
              <Button
                size="sm"
                variant={view === "bar" ? "default" : "outline"}
                onClick={() => setView("bar")}
              >
                막대
              </Button>
            </ButtonGroup>
          </div>
          {query.error && (
            <p role="alert" className="text-destructive text-sm">
              {query.error.message}
            </p>
          )}
          {query.isPending ? (
            <p role="status" className="text-muted-foreground py-10 text-center text-sm">
              단계 처리시간을 불러오는 중
            </p>
          ) : (
            <EChart option={resolveCssVars(option, dark ? "dark" : "light")} height={300} />
          )}
          {data.length > 0 && (
            <div className="overflow-auto rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow>
                    {sortHead("job", "작업 / 처리옵션")}
                    {sortHead("files", "문서 수", "text-right")}
                    {stages.map((id) => sortHead(id, stageLabel(id), "text-right"))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.map(({ job, index }) => (
                    <TableRow key={job.job_id}>
                      <TableCell>
                        <span
                          aria-hidden="true"
                          className="mr-1.5 inline-block size-2.5 rounded-sm align-middle"
                          style={swatch(index)}
                        />
                        <Link className="font-medium hover:underline" href={href(job.job_id)}>
                          #{job.job_id} {job.title}
                        </Link>
                        <div className="text-muted-foreground text-xs">
                          {optionText(job.parameters)}
                        </div>
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {job.file_count.toLocaleString()}
                      </TableCell>
                      {stages.map((id) => {
                        const value = processing(job.job_id, id);
                        return (
                          <TableCell key={id} className="text-right tabular-nums">
                            {value == null ? "—" : duration(value)}
                          </TableCell>
                        );
                      })}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
