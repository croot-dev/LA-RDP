"use client";

import dayjs from "dayjs";
import type { EChartsOption } from "echarts";
import { BoxplotChart, LineChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent } from "echarts/components";
import { CalendarDays } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import type { DateRange } from "react-day-picker";

import { EChart } from "@/components/ardp/echarts";
import { PageHeader } from "@/components/ardp/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  getStepTimings,
  listTimingJobs,
  type ChunkRun,
  type TimingJob,
  type TimingPoint,
} from "@/lib/api/performance";
import { echarts } from "@/lib/charts/echarts";
import { ECHARTS_THEME } from "@/lib/charts/theme";

echarts.use([BoxplotChart, LineChart, ScatterChart, DataZoomComponent]);

const ALL_MODELS = "__all__";
type Range = { from: string; to: string };
type ChartType = "boxplot" | "scatter" | "percentiles" | "chunks";
type AnalysisLevel = "job" | "stage" | "step";

function localDate(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

function recentTwoWeeks(): Range {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const value = (kind: string) => Number(parts.find((part) => part.type === kind)?.value);
  const today = new Date(Date.UTC(value("year"), value("month") - 1, value("day")));
  const from = new Date(today);
  from.setUTCDate(from.getUTCDate() - 13);
  return { from: from.toISOString().slice(0, 10), to: today.toISOString().slice(0, 10) };
}
type PointWithJob = TimingPoint & { jobTitle: string };
type ChunkWithJob = ChunkRun & { jobTitle: string };
type SelectedRun = { kind: "point"; value: PointWithJob } | { kind: "chunk"; value: ChunkWithJob };

function pointKey(point: TimingPoint): string {
  return [
    point.run_id,
    point.attempt_seq,
    point.chunk_no,
    point.section_id,
    point.section_piece,
    point.step,
  ].join(":");
}

function chunkKey(chunk: ChunkRun): string {
  return `${chunk.run_id}:${chunk.attempt_seq}`;
}

function groupKey(point: TimingPoint, level: AnalysisLevel): string {
  if (level === "job") return `Job #${point.job_id}`;
  if (level === "stage") return point.stage === "semantic" ? "의미분석" : "추출";
  return point.step;
}
type StepStats = {
  step: string;
  count: number;
  lower: number;
  q1: number;
  median: number;
  q3: number;
  upper: number;
  p95: number;
  outliers: number;
  threshold: number;
};

function quantile(sorted: number[], fraction: number): number {
  if (!sorted.length) return 0;
  const position = (sorted.length - 1) * fraction;
  const low = Math.floor(position);
  return (
    sorted[low] + ((sorted[Math.ceil(position)] ?? sorted[low]) - sorted[low]) * (position - low)
  );
}

function statsFor(step: string, points: PointWithJob[]): StepStats {
  const values = points.map((point) => point.duration_ms).sort((a, b) => a - b);
  const q1 = quantile(values, 0.25);
  const q3 = quantile(values, 0.75);
  const threshold = q3 + 1.5 * (q3 - q1);
  const regular = values.filter((value) => value <= threshold);
  return {
    step,
    count: values.length,
    lower: values[0] ?? 0,
    q1,
    median: quantile(values, 0.5),
    q3,
    upper: regular.at(-1) ?? q3,
    p95: quantile(values, 0.95),
    outliers: values.length - regular.length,
    threshold,
  };
}

function seconds(value: number): string {
  return `${(value / 1000).toLocaleString("ko-KR", { maximumFractionDigits: 2 })}초`;
}

function escapeHtml(value: unknown): string {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char] ?? char,
  );
}

function pointTooltip(point: PointWithJob): string {
  const stage = point.stage === "semantic" ? "의미분석" : "추출";
  const component = point.stage === "semantic" ? "ardp-domain-context-semantic" : "ardp-extractor";
  const section = point.section_id
    ? `${point.section_id} / chunk ${point.chunk_no}${(point.section_piece ?? 1) > 1 ? ` / 분리 ${point.section_piece}` : ""}`
    : "문서 단위";
  return `<div style="max-width:360px;line-height:1.6">
    <b>${escapeHtml(point.step)}</b> · ${seconds(point.duration_ms)}<br/>
    Job: #${point.job_id} ${escapeHtml(point.jobTitle)}<br/>
    단계: ${stage}<br/>컴포넌트: ${component}<br/>모델: ${escapeHtml(point.models)}<br/>
    Section: ${escapeHtml(section)}<br/>
    Run: ${escapeHtml(point.run_id)} #${point.attempt_seq}<br/>
    Doc: ${escapeHtml(point.doc_id)}
  </div>`;
}

export function PerformanceDashboard() {
  const [jobs, setJobs] = useState<TimingJob[]>([]);
  const [jobIds, setJobIds] = useState<number[]>([]);
  const [jobSearch, setJobSearch] = useState("");
  const [range, setRange] = useState<Range>(recentTwoWeeks);
  const [draftRange, setDraftRange] = useState<DateRange | undefined>({
    from: localDate(range.from),
    to: localDate(range.to),
  });
  const [rangeOpen, setRangeOpen] = useState(false);
  const [points, setPoints] = useState<TimingPoint[]>([]);
  const [chunks, setChunks] = useState<ChunkRun[]>([]);
  const [level, setLevel] = useState<AnalysisLevel>("job");
  const [focusJobId, setFocusJobId] = useState<number | null>(null);
  const [selectedRun, setSelectedRun] = useState<SelectedRun | null>(null);
  const [stage, setStage] = useState<"semantic" | "extract">("semantic");
  const [model, setModel] = useState(ALL_MODELS);
  const [chartType, setChartType] = useState<ChartType>("boxplot");
  const [loading, setLoading] = useState(true);
  const [truncated, setTruncated] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    void listTimingJobs(range.from, range.to, controller.signal)
      .then((result) => {
        setJobs(result.jobs);
        setLoading(false);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setError(cause instanceof Error ? cause.message : "Job 목록 조회 실패");
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [range]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    void getStepTimings(jobIds, range.from, range.to, controller.signal)
      .then((result) => {
        setPoints(result.points);
        setChunks(result.chunks);
        setTruncated(result.truncated);
        setStage(
          result.points.some((point) => point.stage === "semantic") ? "semantic" : "extract",
        );
        setModel(ALL_MODELS);
        setChartType("boxplot");
        setFocusJobId(null);
        setSelectedRun(null);
        setError("");
        setLoading(false);
      })
      .catch((cause: unknown) => {
        if (!controller.signal.aborted) {
          setError(cause instanceof Error ? cause.message : "처리 시간 조회 실패");
          setLoading(false);
        }
      });
    return () => controller.abort();
  }, [jobIds, range]);

  const jobTitles = useMemo(() => new Map(jobs.map((job) => [job.job_id, job.title])), [jobs]);
  const stagePoints = useMemo(
    () =>
      points
        .filter(
          (point) =>
            (focusJobId === null || point.job_id === focusJobId) &&
            (level !== "step" || point.stage === stage),
        )
        .map((point) => ({
          ...point,
          jobTitle: jobTitles.get(point.job_id) ?? "",
        })),
    [points, stage, level, focusJobId, jobTitles],
  );
  const models = useMemo(
    () =>
      [
        ...new Set(
          stagePoints.flatMap((point) =>
            point.models === "UNRECORDED" ? [] : point.models.split(" | "),
          ),
        ),
      ].sort(),
    [stagePoints],
  );
  const selectedModel = models.includes(model) ? model : ALL_MODELS;
  const visible = useMemo(
    () =>
      stagePoints.filter(
        (point) =>
          selectedModel === ALL_MODELS || point.models.split(" | ").includes(selectedModel),
      ),
    [stagePoints, selectedModel],
  );
  const byStep = useMemo(() => {
    const grouped = new Map<string, PointWithJob[]>();
    for (const point of visible) {
      const key = groupKey(point, level);
      const existing = grouped.get(key);
      if (existing) existing.push(point);
      else grouped.set(key, [point]);
    }
    return grouped;
  }, [visible, level]);
  const stepStats = useMemo(
    () =>
      [...byStep]
        .map(([step, values]) => statsFor(step, values))
        .sort((a, b) => a.step.localeCompare(b.step)),
    [byStep],
  );
  const statsMap = useMemo(() => new Map(stepStats.map((item) => [item.step, item])), [stepStats]);
  const outliers = useMemo(
    () =>
      visible
        .filter(
          (point) =>
            point.duration_ms > (statsMap.get(groupKey(point, level))?.threshold ?? Infinity),
        )
        .sort((a, b) => b.duration_ms - a.duration_ms),
    [visible, statsMap, level],
  );

  const visibleChunks = useMemo<ChunkWithJob[]>(
    () =>
      chunks
        .filter(
          (chunk) =>
            (focusJobId === null || chunk.job_id === focusJobId) &&
            (selectedModel === ALL_MODELS || chunk.models.includes(selectedModel)),
        )
        .map((chunk) => ({ ...chunk, jobTitle: jobTitles.get(chunk.job_id) ?? "" })),
    [chunks, selectedModel, focusJobId, jobTitles],
  );
  const chunkMedian = useMemo(() => {
    const groups = new Map<number, number[]>();
    for (const chunk of visibleChunks) {
      const values = groups.get(chunk.chunk_count) ?? [];
      values.push(chunk.duration_ms);
      groups.set(chunk.chunk_count, values);
    }
    return new Map(
      [...groups].map(([count, values]) => [
        count,
        quantile(
          values.sort((a, b) => a - b),
          0.5,
        ),
      ]),
    );
  }, [visibleChunks]);
  const slowChunks = useMemo(
    () =>
      [...visibleChunks].sort(
        (a, b) =>
          b.duration_ms -
          (chunkMedian.get(b.chunk_count) ?? 0) -
          (a.duration_ms - (chunkMedian.get(a.chunk_count) ?? 0)),
      ),
    [visibleChunks, chunkMedian],
  );
  const showChunkChart = visibleChunks.length > 0 && (level !== "step" || stage === "semantic");
  const selectedChartType = chartType === "chunks" && !showChunkChart ? "boxplot" : chartType;

  const chart = useMemo<EChartsOption>(() => {
    if (selectedChartType === "chunks") {
      return {
        animation: false,
        aria: { enabled: true },
        grid: { left: 24, right: 24, top: 24, bottom: 45, containLabel: true },
        tooltip: {
          trigger: "item",
          confine: true,
          backgroundColor: ECHARTS_THEME.card,
          borderColor: ECHARTS_THEME.border,
          textStyle: { color: ECHARTS_THEME.foreground },
          formatter: (params) => {
            const item = params as { data?: { chunk?: ChunkWithJob } };
            const chunk = item.data?.chunk;
            return chunk
              ? `<b>의미분석 ${seconds(chunk.duration_ms)}</b><br/>청크: ${chunk.chunk_count}개<br/>동일 청크 수 중앙값 대비: ${seconds(chunk.duration_ms - (chunkMedian.get(chunk.chunk_count) ?? 0))}<br/>Job: #${chunk.job_id} ${escapeHtml(chunk.jobTitle)}<br/>Run: ${escapeHtml(chunk.run_id)} #${chunk.attempt_seq}<br/>Doc: ${escapeHtml(chunk.doc_id)}<br/>모델: ${escapeHtml(chunk.models.join(" | ") || "UNRECORDED")}`
              : "";
          },
        },
        xAxis: {
          type: "value",
          name: "총 처리 시간(초)",
          min: 0,
          axisLabel: { color: ECHARTS_THEME.mutedForeground },
        },
        yAxis: {
          type: "value",
          name: "청크 수",
          min: 0,
          axisLabel: { color: ECHARTS_THEME.mutedForeground },
          splitLine: { lineStyle: { color: ECHARTS_THEME.border } },
        },
        series: [
          {
            type: "line",
            name: "청크 수별 중앙값",
            data: [...chunkMedian]
              .sort(([a], [b]) => a - b)
              .map(([count, duration]) => [duration / 1000, count]),
            showSymbol: false,
            silent: true,
            lineStyle: { color: ECHARTS_THEME.destructive, width: 2, type: "dashed" },
          },
          {
            type: "scatter",
            name: "의미분석 run",
            symbolSize: 9,
            itemStyle: { color: ECHARTS_THEME.primary, opacity: 0.65 },
            data: visibleChunks.map((chunk) => ({
              value: [chunk.duration_ms / 1000, chunk.chunk_count],
              chunk,
              itemStyle:
                selectedRun?.kind === "chunk" && chunkKey(selectedRun.value) === chunkKey(chunk)
                  ? { color: ECHARTS_THEME.destructive, opacity: 1 }
                  : undefined,
              symbolSize:
                selectedRun?.kind === "chunk" && chunkKey(selectedRun.value) === chunkKey(chunk)
                  ? 16
                  : 9,
            })),
          },
        ],
      };
    }
    const index = new Map(stepStats.map((item, position) => [item.step, position]));
    const normal: { value: [number, number]; point: PointWithJob }[] = [];
    const unusual: { value: [number, number]; point: PointWithJob }[] = [];
    for (const point of visible) {
      const key = groupKey(point, level);
      const stepIndex = index.get(key);
      const summary = statsMap.get(key);
      if (stepIndex === undefined || !summary) continue;
      const datum = {
        value: [stepIndex, point.duration_ms / 1000] as [number, number],
        point,
        symbolSize:
          selectedRun?.kind === "point" && pointKey(selectedRun.value) === pointKey(point)
            ? 16
            : undefined,
      };
      (point.duration_ms > summary.threshold ? unusual : normal).push(datum);
    }
    return {
      animation: false,
      aria: { enabled: true },
      grid: { left: 22, right: 24, top: 24, bottom: 115, containLabel: true },
      tooltip: {
        trigger: "item",
        confine: true,
        enterable: true,
        backgroundColor: ECHARTS_THEME.card,
        borderColor: ECHARTS_THEME.border,
        textStyle: { color: ECHARTS_THEME.foreground },
        formatter: (params) => {
          const item = params as {
            seriesType?: string;
            dataIndex?: number;
            data?: { point?: PointWithJob };
          };
          if (item.data?.point) return pointTooltip(item.data.point);
          const summary = stepStats[item.dataIndex ?? -1];
          return summary
            ? `<b>${escapeHtml(summary.step)}</b><br/>샘플: ${summary.count}<br/>중앙값: ${seconds(summary.median)}<br/>Q1–Q3: ${seconds(summary.q1)}–${seconds(summary.q3)}<br/>p95: ${seconds(summary.p95)}<br/>이상치: ${summary.outliers}`
            : "";
        },
      },
      xAxis: {
        type: "category",
        data: stepStats.map((item) => item.step),
        axisLabel: { rotate: 35, interval: 0, color: ECHARTS_THEME.mutedForeground },
      },
      yAxis: {
        type: "value",
        name: "초",
        min: 0,
        axisLabel: { color: ECHARTS_THEME.mutedForeground },
        splitLine: { lineStyle: { color: ECHARTS_THEME.border } },
      },
      dataZoom:
        stepStats.length > 12
          ? [
              { type: "slider", xAxisIndex: 0, bottom: 4, height: 18, start: 0, end: 100 },
              { type: "inside", xAxisIndex: 0 },
            ]
          : [],
      series:
        selectedChartType === "percentiles"
          ? [
              {
                name: "중앙값",
                type: "bar",
                data: stepStats.map((item) => item.median / 1000),
                itemStyle: { color: ECHARTS_THEME.primary },
                barMaxWidth: 22,
              },
              {
                name: "p95",
                type: "bar",
                data: stepStats.map((item) => item.p95 / 1000),
                itemStyle: { color: ECHARTS_THEME.destructive },
                barMaxWidth: 22,
              },
            ]
          : [
              ...(selectedChartType === "boxplot"
                ? [
                    {
                      name: "분포",
                      type: "boxplot" as const,
                      data: stepStats.map((item) =>
                        [item.lower, item.q1, item.median, item.q3, item.upper].map(
                          (value) => value / 1000,
                        ),
                      ),
                      itemStyle: {
                        color: ECHARTS_THEME.primary,
                        borderColor: ECHARTS_THEME.primary,
                        opacity: 0.5,
                      },
                    },
                  ]
                : []),
              ...(selectedChartType === "scatter"
                ? [
                    {
                      name: "실행",
                      type: "scatter" as const,
                      data: normal,
                      symbolSize: 5,
                      itemStyle: { color: ECHARTS_THEME.primary, opacity: 0.5 },
                    },
                  ]
                : []),
              {
                name: "느린 이상치",
                type: "scatter",
                data: unusual,
                symbolSize: 9,
                itemStyle: { color: ECHARTS_THEME.destructive },
              },
            ],
    };
  }, [
    visible,
    stepStats,
    statsMap,
    level,
    selectedChartType,
    visibleChunks,
    chunkMedian,
    selectedRun,
  ]);

  const hasStage = (value: "semantic" | "extract") => points.some((point) => point.stage === value);
  const rangeLabel = `${range.from} ~ ${range.to}`;
  const analysisLabel = level === "job" ? "Job" : level === "stage" ? "단계" : "하위 step";
  const drillInto = (group: string) => {
    if (level === "job") {
      const id = Number(group.replace("Job #", ""));
      if (Number.isFinite(id)) {
        setFocusJobId(id);
        setLevel("stage");
        setSelectedRun(null);
      }
    } else if (level === "stage") {
      setStage(group === "의미분석" ? "semantic" : "extract");
      setLevel("step");
      setSelectedRun(null);
    }
  };
  const onChartClick = (params: Record<string, unknown>) => {
    const data = params.data as { point?: PointWithJob; chunk?: ChunkWithJob } | undefined;
    if (data?.point) setSelectedRun({ kind: "point", value: data.point });
    else if (data?.chunk) setSelectedRun({ kind: "chunk", value: data.chunk });
    else if (typeof params.dataIndex === "number") {
      const group = stepStats[params.dataIndex]?.step;
      if (group) drillInto(group);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="처리 속도 이상치"
        description="Job별 추출·의미분석의 모든 하위 step 분포를 비교합니다."
        path={[{ label: "Dashboard", href: "/" }, { label: "Performance" }]}
      />
      <nav
        aria-label="분석 경로"
        className="text-muted-foreground flex flex-wrap items-center gap-2 text-sm"
      >
        <Button
          size="sm"
          variant="ghost"
          onClick={() => {
            setFocusJobId(null);
            setLevel("job");
            setSelectedRun(null);
          }}
        >
          전체 Job
        </Button>
        {focusJobId !== null && (
          <>
            <span>›</span>
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setLevel("stage");
                setSelectedRun(null);
              }}
            >
              Job #{focusJobId}
            </Button>
          </>
        )}
        {level === "step" && (
          <>
            <span>›</span>
            <span>{stage === "semantic" ? "의미분석" : "추출"} · 하위 step</span>
          </>
        )}
      </nav>
      <Card>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-end gap-3">
            <div className="space-y-1">
              <span className="block text-sm font-medium">완료 기간</span>
              <Popover
                open={rangeOpen}
                onOpenChange={(open) => {
                  setRangeOpen(open);
                  if (open) setDraftRange({ from: localDate(range.from), to: localDate(range.to) });
                }}
              >
                <PopoverTrigger asChild>
                  <Button variant="outline" aria-label="완료 기간 범위 선택">
                    <CalendarDays className="size-4" />
                    {rangeLabel}
                  </Button>
                </PopoverTrigger>
                <PopoverContent align="start" className="w-auto space-y-3 p-0">
                  <Calendar
                    mode="range"
                    selected={draftRange}
                    onSelect={setDraftRange}
                    numberOfMonths={2}
                    defaultMonth={draftRange?.from}
                    timeZone="Asia/Seoul"
                  />
                  <div className="flex items-center justify-between gap-2 border-t px-3 pb-3 pt-2">
                    <span className="text-muted-foreground text-xs">완료일 · 한국 시간</span>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setRange(recentTwoWeeks());
                          setJobIds([]);
                          setRangeOpen(false);
                        }}
                      >
                        초기화
                      </Button>
                      <Button
                        size="sm"
                        disabled={!draftRange?.from || !draftRange?.to}
                        onClick={() => {
                          if (!draftRange?.from || !draftRange.to) return;
                          setRange({
                            from: dayjs(draftRange.from).format("YYYY-MM-DD"),
                            to: dayjs(draftRange.to).format("YYYY-MM-DD"),
                          });
                          setJobIds([]);
                          setRangeOpen(false);
                        }}
                      >
                        적용
                      </Button>
                    </div>
                  </div>
                </PopoverContent>
              </Popover>
            </div>
            <div className="space-y-1">
              <span className="block text-sm font-medium">Job</span>
              <Popover>
                <PopoverTrigger asChild>
                  <Button variant="outline" aria-label="Job 여러 개 선택">
                    {jobIds.length
                      ? `${jobIds.length}개 Job 선택됨`
                      : `기간 내 모든 Job (${jobs.length})`}
                  </Button>
                </PopoverTrigger>
                <PopoverContent align="start" className="w-80 space-y-3">
                  <Input
                    aria-label="Job 검색"
                    placeholder="Job ID 또는 이름 검색"
                    value={jobSearch}
                    onChange={(event) => setJobSearch(event.target.value)}
                  />
                  <div className="flex gap-2">
                    <Button size="sm" variant="ghost" onClick={() => setJobIds([])}>
                      기간 내 모두 보기
                    </Button>
                  </div>
                  <div className="max-h-64 space-y-2 overflow-y-auto">
                    {jobs
                      .filter((job) =>
                        `${job.job_id} ${job.title}`
                          .toLowerCase()
                          .includes(jobSearch.toLowerCase()),
                      )
                      .map((job) => (
                        <label
                          key={job.job_id}
                          className="flex cursor-pointer items-start gap-2 text-sm"
                        >
                          <Checkbox
                            checked={jobIds.includes(job.job_id)}
                            disabled={!jobIds.includes(job.job_id) && jobIds.length >= 100}
                            onCheckedChange={(checked) =>
                              setJobIds((current) =>
                                checked
                                  ? [...current, job.job_id]
                                  : current.filter((id) => id !== job.job_id),
                              )
                            }
                          />
                          <span className="min-w-0 break-words">
                            #{job.job_id} · {job.title}
                          </span>
                        </label>
                      ))}
                  </div>
                  <p className="text-muted-foreground text-xs">
                    이 기간에 기록이 있는 Job만 표시합니다. 선택하지 않으면 모두 조회합니다. 최대
                    100개 선택 가능.
                  </p>
                </PopoverContent>
              </Popover>
            </div>
            <div className="space-y-1">
              <span className="block text-sm font-medium">분석 수준</span>
              <Select
                value={level}
                onValueChange={(value) => {
                  setLevel(value as AnalysisLevel);
                  setSelectedRun(null);
                }}
              >
                <SelectTrigger aria-label="분석 수준">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="job">Job별</SelectItem>
                  <SelectItem value="stage">단계별</SelectItem>
                  <SelectItem value="step">단계 내 하위 step별</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {level === "step" && (
              <Select
                value={stage}
                onValueChange={(value) => {
                  setStage(value as "semantic" | "extract");
                  setModel(ALL_MODELS);
                }}
              >
                <SelectTrigger aria-label="단계">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {hasStage("semantic") && (
                    <SelectItem value="semantic">의미분석 · chunk</SelectItem>
                  )}
                  {hasStage("extract") && <SelectItem value="extract">추출 · 문서</SelectItem>}
                </SelectContent>
              </Select>
            )}
            {models.length > 0 && (
              <Select value={selectedModel} onValueChange={setModel}>
                <SelectTrigger aria-label="모델" className="max-w-[320px]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL_MODELS}>모든 모델</SelectItem>
                  {models.map((name) => (
                    <SelectItem key={name} value={name}>
                      {name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
          </div>
          {loading && (
            <p className="text-muted-foreground text-sm">DB에서 처리 시간을 불러오는 중입니다.</p>
          )}
          {error && (
            <p role="alert" className="text-destructive text-sm">
              {error}
            </p>
          )}
          {truncated && (
            <p className="text-destructive text-sm">
              최대 50,000개 점만 표시했습니다. Job 또는 기간을 좁혀주세요.
            </p>
          )}
          {models.length === 0 && stagePoints.length > 0 && (
            <p className="text-muted-foreground text-xs">
              선택한 범위에 모델 정보가 없어 모델 필터를 숨겼습니다.
            </p>
          )}
        </CardContent>
      </Card>

      {visible.length > 0 ? (
        <>
          <p className="text-muted-foreground text-xs">
            Job·단계 수준은 해당 범위의 세부 step 실행 시간을 묶어 비교합니다. Job 전체 경과 시간을
            합산한 값은 아닙니다.
          </p>
          <div className="grid gap-3 sm:grid-cols-3">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">
                  {selectedChartType === "chunks" ? "의미분석 run" : analysisLabel}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {selectedChartType === "chunks"
                  ? visibleChunks.length.toLocaleString()
                  : stepStats.length}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">
                  {selectedChartType === "chunks" ? "청크 합계" : "실행 수"}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {selectedChartType === "chunks"
                  ? visibleChunks.reduce((sum, item) => sum + item.chunk_count, 0).toLocaleString()
                  : visible.length.toLocaleString()}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">
                  {selectedChartType === "chunks" ? "중앙 처리 시간" : "느린 이상치"}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-2xl font-semibold">
                {selectedChartType === "chunks"
                  ? seconds(
                      quantile(
                        visibleChunks.map((item) => item.duration_ms).sort((a, b) => a - b),
                        0.5,
                      ),
                    )
                  : outliers.length.toLocaleString()}
              </CardContent>
            </Card>
          </div>
          <Card>
            <CardHeader className="flex flex-wrap items-center justify-between gap-3">
              <CardTitle>
                {selectedChartType === "chunks"
                  ? "청크 수와 처리 시간"
                  : `${analysisLabel}별 처리 시간 분포`}
              </CardTitle>
              <Tabs
                value={selectedChartType}
                onValueChange={(value) => setChartType(value as ChartType)}
              >
                <TabsList aria-label="차트 유형">
                  <TabsTrigger value="boxplot">박스플롯</TabsTrigger>
                  <TabsTrigger value="scatter">실행 점</TabsTrigger>
                  <TabsTrigger value="percentiles">중앙값·p95</TabsTrigger>
                  {showChunkChart && <TabsTrigger value="chunks">시간 × 청크 수</TabsTrigger>}
                </TabsList>
              </Tabs>
            </CardHeader>
            <CardContent>
              <EChart
                option={chart}
                height={540}
                renderer="canvas"
                onEvents={{ click: onChartClick }}
              />
              <p className="text-muted-foreground text-xs">
                {selectedChartType === "chunks"
                  ? "점 하나가 의미분석 문서 run 하나입니다. x축은 run 전체 처리 시간, y축은 생성된 청크 수입니다."
                  : selectedChartType === "boxplot"
                    ? "박스는 Q1·중앙값·Q3, 수염은 일반 범위입니다. 빨간 점은 Q3 + 1.5×IQR을 넘는 실행입니다."
                    : selectedChartType === "scatter"
                      ? "각 점은 실행 한 건입니다. 빨간 점은 해당 step의 Q3 + 1.5×IQR을 넘습니다."
                      : "step별 중앙값과 p95를 나란히 비교합니다. 자세한 실행은 실행 점 차트에서 확인하세요."}
                {selectedChartType !== "percentiles" &&
                  " 점에 마우스를 올리면 Job과 run을 볼 수 있습니다."}
                {selectedChartType === "chunks" &&
                  " 점선은 같은 청크 수 실행의 중앙값입니다. 해당 청크 수의 실행이 1건이면 편차는 0초입니다."}
                {level !== "step" &&
                  selectedChartType !== "chunks" &&
                  " 차트 또는 요약 행을 클릭하면 다음 수준으로 이동합니다."}
              </p>
            </CardContent>
          </Card>
          {selectedRun && (
            <Card>
              <CardHeader className="flex flex-row items-center justify-between">
                <CardTitle>선택한 실행</CardTitle>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setFocusJobId(selectedRun.value.job_id);
                      setLevel("stage");
                      setSelectedRun(null);
                    }}
                  >
                    이 Job 단계별 보기
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setSelectedRun(null)}>
                    닫기
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  Job:{" "}
                  <Link
                    className="text-primary hover:underline"
                    href={`/jobs/${selectedRun.value.job_id}`}
                  >
                    #{selectedRun.value.job_id} {selectedRun.value.jobTitle}
                  </Link>
                </div>
                <div>
                  단계:{" "}
                  {selectedRun.kind === "chunk"
                    ? "의미분석"
                    : selectedRun.value.stage === "semantic"
                      ? "의미분석"
                      : "추출"}
                </div>
                <div>
                  컴포넌트:{" "}
                  {selectedRun.kind === "chunk" || selectedRun.value.stage === "semantic"
                    ? "ardp-domain-context-semantic"
                    : "ardp-extractor"}
                </div>
                <div>처리 시간: {seconds(selectedRun.value.duration_ms)}</div>
                {selectedRun.kind === "point" ? (
                  <>
                    <div>세부 step: {selectedRun.value.step}</div>
                    <div>
                      Section: {selectedRun.value.section_id ?? "문서 단위"}
                      {selectedRun.value.chunk_no !== null
                        ? ` / chunk ${selectedRun.value.chunk_no}`
                        : ""}
                      {(selectedRun.value.section_piece ?? 1) > 1
                        ? ` / 분리 ${selectedRun.value.section_piece}`
                        : ""}
                    </div>
                    <div>모델: {selectedRun.value.models}</div>
                  </>
                ) : (
                  <>
                    <div>청크 수: {selectedRun.value.chunk_count}개</div>
                    <div>
                      동일 청크 수 중앙값 대비:{" "}
                      {seconds(
                        selectedRun.value.duration_ms -
                          (chunkMedian.get(selectedRun.value.chunk_count) ?? 0),
                      )}
                    </div>
                    <div>모델: {selectedRun.value.models.join(" | ") || "UNRECORDED"}</div>
                  </>
                )}
                <div className="break-all font-mono text-xs">
                  Run: {selectedRun.value.run_id} #{selectedRun.value.attempt_seq}
                </div>
                <div className="break-all font-mono text-xs">Doc: {selectedRun.value.doc_id}</div>
              </CardContent>
            </Card>
          )}
          {selectedChartType !== "chunks" && (
            <>
              <Card>
                <CardHeader>
                  <CardTitle>{analysisLabel} 요약</CardTitle>
                </CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>{analysisLabel}</TableHead>
                        <TableHead>실행</TableHead>
                        <TableHead>중앙값</TableHead>
                        <TableHead>Q1–Q3</TableHead>
                        <TableHead>p95</TableHead>
                        <TableHead>이상치</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {stepStats.map((item) => (
                        <TableRow
                          key={item.step}
                          onClick={() => drillInto(item.step)}
                          className={
                            level === "step" ? undefined : "hover:bg-muted/50 cursor-pointer"
                          }
                        >
                          <TableCell className="font-medium">{item.step}</TableCell>
                          <TableCell>{item.count.toLocaleString()}</TableCell>
                          <TableCell>{seconds(item.median)}</TableCell>
                          <TableCell>
                            {seconds(item.q1)}–{seconds(item.q3)}
                          </TableCell>
                          <TableCell>{seconds(item.p95)}</TableCell>
                          <TableCell>{item.outliers}</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>
                    느린 실행 상위 20건 <Badge variant="secondary">{outliers.length}건</Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Job</TableHead>
                        <TableHead>단계 / step</TableHead>
                        <TableHead>Section</TableHead>
                        <TableHead>처리 시간</TableHead>
                        <TableHead>Run</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {outliers.slice(0, 20).map((point) => (
                        <TableRow
                          key={pointKey(point)}
                          onClick={() => setSelectedRun({ kind: "point", value: point })}
                          className={`hover:bg-muted/50 cursor-pointer ${selectedRun?.kind === "point" && pointKey(selectedRun.value) === pointKey(point) ? "bg-muted" : ""}`}
                        >
                          <TableCell>
                            <Link
                              href={`/jobs/${point.job_id}`}
                              className="text-primary hover:underline"
                            >
                              #{point.job_id} {point.jobTitle}
                            </Link>
                          </TableCell>
                          <TableCell>
                            {point.stage === "semantic" ? "의미분석" : "추출"} / {point.step}
                          </TableCell>
                          <TableCell>
                            {point.section_id
                              ? `${point.section_id} / ${point.chunk_no}${(point.section_piece ?? 1) > 1 ? ` / 분리 ${point.section_piece}` : ""}`
                              : "문서"}
                          </TableCell>
                          <TableCell>{seconds(point.duration_ms)}</TableCell>
                          <TableCell
                            className="max-w-48 truncate font-mono text-xs"
                            title={point.run_id}
                          >
                            {point.run_id}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                  {!outliers.length && (
                    <p className="text-muted-foreground py-4 text-sm">
                      현재 범위에 느린 이상치가 없습니다.
                    </p>
                  )}
                </CardContent>
              </Card>
            </>
          )}
          {selectedChartType === "chunks" && (
            <Card>
              <CardHeader>
                <CardTitle>같은 청크 수에 비해 느린 의미분석 run 20건</CardTitle>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Job</TableHead>
                      <TableHead>청크 수</TableHead>
                      <TableHead>처리 시간</TableHead>
                      <TableHead>중앙값 대비</TableHead>
                      <TableHead>Run</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {slowChunks.slice(0, 20).map((chunk) => (
                      <TableRow
                        key={chunkKey(chunk)}
                        onClick={() => setSelectedRun({ kind: "chunk", value: chunk })}
                        className={`hover:bg-muted/50 cursor-pointer ${selectedRun?.kind === "chunk" && chunkKey(selectedRun.value) === chunkKey(chunk) ? "bg-muted" : ""}`}
                      >
                        <TableCell>
                          <Link
                            href={`/jobs/${chunk.job_id}`}
                            className="text-primary hover:underline"
                          >
                            #{chunk.job_id} {chunk.jobTitle}
                          </Link>
                        </TableCell>
                        <TableCell>{chunk.chunk_count}</TableCell>
                        <TableCell>{seconds(chunk.duration_ms)}</TableCell>
                        <TableCell>
                          {seconds(chunk.duration_ms - (chunkMedian.get(chunk.chunk_count) ?? 0))}
                        </TableCell>
                        <TableCell
                          className="max-w-48 truncate font-mono text-xs"
                          title={chunk.run_id}
                        >
                          {chunk.run_id}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          )}
        </>
      ) : (
        !loading &&
        !error && (
          <Card>
            <CardContent className="text-muted-foreground text-sm">
              선택한 Job·기간에 처리 시간 기록이 없습니다.
            </CardContent>
          </Card>
        )
      )}
    </div>
  );
}
