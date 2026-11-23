"use client";

import dayjs from "dayjs";
import type { ECharts } from "echarts";
import { CustomChart, LineChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent, MarkLineComponent } from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import { Info, X } from "lucide-react";
import Link from "next/link";
import {
  type KeyboardEvent,
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { EChart } from "@/components/ardp/echarts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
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
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import {
  type JobStageTimings,
  MAX_TIMING_JOBS,
  type StageTiming,
  type TimingJob,
  type TimingPoint,
} from "@/lib/api/performance";
import { echarts } from "@/lib/charts/echarts";
import { ECHARTS_THEME } from "@/lib/charts/theme";

import {
  escapeHtml,
  jobColor,
  jobName,
  resolveCssVars,
  stageLineOption,
  COLORED_JOBS,
  startScatterOption,
  stepComboOption,
  TIMELINE_ROWS,
  type TimelineSpan,
  timelineOption,
} from "./timing-charts";
import {
  duration,
  epoch,
  executionKey,
  isOpen,
  runKey,
  runStartsOf,
  standing,
  seconds,
  STAGE_STATUS_LABEL,
  stageLabel,
  stepStats,
  summarize,
  unitKey,
  unitOf,
} from "./timing-stats";

echarts.use([
  CustomChart,
  LineChart,
  ScatterChart,
  DataZoomComponent,
  MarkLineComponent,
  CanvasRenderer,
]);

const JOB_STATUS_LABEL: Readonly<Record<string, string>> = {
  DRAFT: "초안",
  RUNNING: "실행 중",
  STANDBY: "검수 대기",
  DONE: "완료",
  FAILED: "실패",
  CANCELED: "취소",
};

/** 실행 목록을 한 번에 그리는 행 수. 수천 건을 한 번에 그리면 표가 멈춤. */
const LIST_PAGE = 50;

/** 실행 기록이 조회 한도에서 잘렸을 때 P95 옆 표기. */
const REFERENCE_NOTE = "일부 데이터 기준 참고값";

function onActivate(action: () => void) {
  return (event: KeyboardEvent) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      action();
    }
  };
}

const ROW_CLASS = "hover:bg-muted/50 focus-visible:bg-muted cursor-pointer outline-none";

/**
 * 카테고리 축 차트에서 칸 전체를 선택 영역으로 쓰는 `onChartReady`.
 *
 * @remarks
 * 점이나 막대에 정확히 닿지 않아도 그 칸(axis 포인터 음영) 안을 누르면 선택. 값이 없어 그려진
 * 점이 없는 칸도 선택 가능. 차트 인스턴스는 한 번만 준비되므로 최신 콜백은 ref 로 참조.
 *
 * @remarks
 * ECharts 의 계열 클릭이 같은 클릭의 zr 이벤트보다 먼저 전달됨. `onItem` 이 처리한 클릭은 칸
 * 선택에서 제외.
 *
 * @param resolve - 칸 번호를 받아 선택 대상을 반환. 선택할 수 없는 칸이면 `null`
 * @param onPick - 선택 대상을 받는 콜백
 * @param onItem - 점 · 막대를 직접 누른 클릭. 처리했으면 `true`
 */
function useBandClick<T>(
  resolve: (index: number) => T | null,
  onPick: (target: T) => void,
  onItem?: (params: Record<string, unknown>) => boolean,
) {
  const latest = useRef({ resolve, onPick, onItem });
  useEffect(() => {
    latest.current = { resolve, onPick, onItem };
  });
  return useCallback((chart: ECharts) => {
    const zr = chart.getZr();
    let handled = false;
    const targetAt = (x: number, y: number) => {
      if (!chart.containPixel({ gridIndex: 0 }, [x, y])) return null;
      const [index] = chart.convertFromPixel({ gridIndex: 0 }, [x, y]) as number[];
      return Number.isFinite(index) ? latest.current.resolve(Math.round(index)) : null;
    };
    chart.on("click", (params) => {
      handled = latest.current.onItem?.(params as unknown as Record<string, unknown>) ?? false;
    });
    zr.on("click", (event) => {
      if (handled) {
        handled = false;
        return;
      }
      const target = targetAt(event.offsetX, event.offsetY);
      if (target !== null) latest.current.onPick(target);
    });
    zr.on("mousemove", (event) => {
      zr.setCursorStyle(targetAt(event.offsetX, event.offsetY) !== null ? "pointer" : "default");
    });
  }, []);
}

function Stat({ label, value, note }: { label: string; value: ReactNode; note?: ReactNode }) {
  return (
    <Card className="gap-1 py-4">
      <CardHeader className="px-4">
        <CardTitle className="text-muted-foreground text-sm font-normal">{label}</CardTitle>
      </CardHeader>
      <CardContent className="px-4 text-xl font-semibold">
        {value}
        {note && <p className="text-muted-foreground mt-1 text-xs font-normal">{note}</p>}
      </CardContent>
    </Card>
  );
}

/** 작업 계열 색 표시. 범례와 같은 색을 표 행에도 붙여 차트와 연결. */
function JobSwatch({ index }: { index: number }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block size-2.5 shrink-0 rounded-full"
      style={{ background: jobColor(index), opacity: index < COLORED_JOBS ? 1 : 0.5 }}
    />
  );
}

/** P95 초과 표시. 차트의 꼬리 색과 같은 색 점으로 연결하고, 실패 배지와 구분. */
function TailBadge({ title }: { title?: string }) {
  return (
    <Badge variant="outline" title={title}>
      <span
        aria-hidden="true"
        className="inline-block size-2 rounded-full"
        style={{ background: ECHARTS_THEME.attention }}
      />
      P95 초과
    </Badge>
  );
}

/** 실행 한 건의 소속 표기. 문서 단위 step 이면 문서 이름만. */
function pointLabel(point: TimingPoint): string {
  const doc = point.doc_name || point.doc_id;
  if (point.chunk_no === null) return doc;
  const piece = (point.section_piece ?? 1) > 1 ? ` (분리 ${point.section_piece})` : "";
  return `${doc} · Chunk ${point.chunk_no}${piece}`;
}

/* ── 전체 작업 ──────────────────────────────────────────────────────── */

interface JobListProps {
  jobs: TimingJob[];
  /** 행을 선택하면 그 작업 하나로 분석. */
  onOpen: (jobId: number) => void;
  /** 체크한 작업들을 함께 분석. */
  onAnalyze: (jobIds: number[]) => void;
}

/** 기간 내 작업 검색 · 선택 목록. */
export function JobList({ jobs, onOpen, onAnalyze }: JobListProps) {
  const [search, setSearch] = useState("");
  const [checked, setChecked] = useState<number[]>([]);
  const shown = jobs.filter((job) =>
    `${job.job_id} ${job.title}`.toLowerCase().includes(search.trim().toLowerCase()),
  );
  const full = checked.length >= MAX_TIMING_JOBS;
  const allShown = shown.length > 0 && shown.every((job) => checked.includes(job.job_id));
  const toggle = (jobId: number, on: boolean) =>
    setChecked((current) =>
      on ? [...current, jobId].slice(0, MAX_TIMING_JOBS) : current.filter((id) => id !== jobId),
    );

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle>기간 내 작업 {jobs.length.toLocaleString()}건</CardTitle>
        <div className="flex flex-wrap items-center gap-2">
          <Input
            aria-label="작업 목록 검색"
            className="w-64"
            placeholder="작업 번호 또는 이름"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <Button disabled={!checked.length} onClick={() => onAnalyze(checked)}>
            선택한 {checked.length}개 비교
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-10">
                <Checkbox
                  aria-label="보이는 작업 모두 선택"
                  checked={allShown}
                  onCheckedChange={(on) =>
                    setChecked((current) =>
                      on
                        ? [...new Set([...current, ...shown.map((job) => job.job_id)])].slice(
                            0,
                            MAX_TIMING_JOBS,
                          )
                        : current.filter((id) => !shown.some((job) => job.job_id === id)),
                    )
                  }
                />
              </TableHead>
              <TableHead>작업</TableHead>
              <TableHead>상태</TableHead>
              <TableHead>마지막 처리</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((job) => {
              const on = checked.includes(job.job_id);
              return (
                <TableRow
                  key={job.job_id}
                  tabIndex={0}
                  className={ROW_CLASS}
                  onClick={() => onOpen(job.job_id)}
                  onKeyDown={onActivate(() => onOpen(job.job_id))}
                >
                  <TableCell onClick={(event) => event.stopPropagation()}>
                    <Checkbox
                      aria-label={`작업 #${job.job_id} 선택`}
                      checked={on}
                      disabled={!on && full}
                      onCheckedChange={(value) => toggle(job.job_id, value === true)}
                    />
                  </TableCell>
                  <TableCell className="font-medium">
                    #{job.job_id} · {job.title}
                  </TableCell>
                  <TableCell>{JOB_STATUS_LABEL[job.status] ?? job.status}</TableCell>
                  <TableCell>{dayjs(job.completed_at).format("YYYY-MM-DD HH:mm")}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
        {!shown.length && (
          <p className="text-muted-foreground py-4 text-sm">
            {jobs.length
              ? "검색 조건에 맞는 작업이 없습니다."
              : "이 기간에 처리 기록이 있는 작업이 없습니다."}
          </p>
        )}
      </CardContent>
    </Card>
  );
}

/* ── 선택한 작업: 단계별 시간 ──────────────────────────────────────── */

function chunkCell(stage: StageTiming): string {
  if (stage.stage_id !== "semantic") return "해당 없음";
  if (stage.chunk_count === null) return stage.completed_runs ? "미수집" : "—";
  return stage.chunk_count.toLocaleString();
}

function statusCell(stage: StageTiming): string {
  const label = STAGE_STATUS_LABEL[stage.status] ?? stage.status;
  const parts = [label];
  if (stage.failed_runs && stage.status === "completed") parts.push(`실패 ${stage.failed_runs}건`);
  if (stage.attempts > stage.runs) parts.push(`재시도 ${stage.attempts - stage.runs}회`);
  if (stage.processing_ms === null && (stage.status === "completed" || stage.status === "failed")) {
    parts.push("시간 미수집");
  }
  return parts.join(" · ");
}

function timeCell(stage: StageTiming, value: number | null): string {
  if (value === null) return "—";
  return `${duration(value)}${isOpen(stage) ? " (진행 중)" : ""}`;
}

interface StageOverviewProps {
  jobs: JobStageTimings[];
  /** step 기록이 있는 단계. 이 단계만 하위 분석으로 진입 가능. */
  drillable: ReadonlySet<string>;
  /** 단계 칸을 선택. 여러 작업이면 선택한 작업 전체의 실행 기록으로 분석. */
  onSelectStage: (stageId: string) => void;
  /** 작업 하나를 골라 그 작업만 분석. `stageId` 가 있으면 그 단계로 바로 진입. */
  onOpenJob: (jobId: number, stageId: string | null) => void;
}

export function StageOverview({ jobs, drillable, onSelectStage, onOpenJob }: StageOverviewProps) {
  const many = jobs.length > 1;
  const stageIds = jobs[0]?.stages.map((stage) => stage.stage_id) ?? [];
  // 마우스가 올라간 점의 작업 순번. 툴팁이 그려질 때 읽으므로 state 가 아닌 ref.
  const hovered = useRef<number | null>(null);
  // 차트 이벤트는 준비 시 한 번만 등록되므로 최신 작업 목록은 ref 로 참조.
  const jobsRef = useRef(jobs);
  useEffect(() => {
    jobsRef.current = jobs;
  });
  const option = useMemo(() => stageLineOption(jobs, () => hovered.current), [jobs]);
  // 칸을 누르면 선택한 작업 전체(합산)로, 여러 작업일 때 점을 누르면 그 작업의 단계로 진입.
  const onStageChartReady = useBandClick(
    (index) => {
      const stageId = stageIds[index];
      return stageId && drillable.has(stageId) ? stageId : null;
    },
    onSelectStage,
    (params) => {
      if (!many) return false;
      const data = params.data as { jobId?: number; value?: unknown } | null;
      // 선 계열은 작업 순서와 같은 위치, 실행 중 점은 데이터에 작업 번호를 보관.
      const line = params.seriesType === "line";
      const jobId = line ? jobs[params.seriesIndex as number]?.job_id : data?.jobId;
      const index = line
        ? (params.dataIndex as number)
        : Array.isArray(data?.value)
          ? Number(data.value[0])
          : -1;
      const stageId = stageIds[index];
      if (jobId === undefined || !stageId || !drillable.has(stageId)) return false;
      onOpenJob(jobId, stageId);
      return true;
    },
  );
  // 점에 올리고 내릴 때 툴팁을 같은 위치에서 다시 그려 작업 툴팁과 칸 툴팁을 전환.
  const onStageReady = useCallback(
    (chart: ECharts) => {
      onStageChartReady(chart);
      const refresh = (params: unknown, next: number | null) => {
        hovered.current = next;
        const event = (params as { event?: { offsetX: number; offsetY: number } }).event;
        if (event) chart.dispatchAction({ type: "showTip", x: event.offsetX, y: event.offsetY });
      };
      chart.on("mouseover", (params) => {
        const { seriesType, seriesIndex, data } = params as {
          seriesType?: string;
          seriesIndex?: number;
          data?: { jobId?: number };
        };
        const index =
          seriesType === "line"
            ? (seriesIndex ?? -1)
            : jobsRef.current.findIndex((job) => job.job_id === data?.jobId);
        if (index >= 0) refresh(params, index);
      });
      chart.on("mouseout", (params) => refresh(params, null));
    },
    [onStageChartReady],
  );

  const longest = jobs
    .flatMap((job) => job.stages.map((stage) => ({ job, stage })))
    .filter(({ stage }) => stage.processing_ms !== null && !isOpen(stage))
    .reduce<{ job: JobStageTimings; stage: StageTiming } | null>(
      (best, item) =>
        (item.stage.processing_ms ?? 0) > (best?.stage.processing_ms ?? -1) ? item : best,
      null,
    );
  const chunks = jobs
    .map((job) => job.stages.find((stage) => stage.stage_id === "semantic")?.chunk_count)
    .filter((count): count is number => typeof count === "number");

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-3">
        {many ? (
          <Stat label="선택한 작업" value={`${jobs.length}개`} />
        ) : (
          <Stat
            label="단계 수"
            value={`${jobs[0].stages.filter((s) => s.status !== "not_run").length} / ${stageIds.length}`}
          />
        )}
        <Stat
          label="완료된 Chunk 수"
          value={chunks.length ? chunks.reduce((sum, n) => sum + n, 0).toLocaleString() : "—"}
        />
        <Stat
          label="가장 오래 걸린 단계"
          value={
            longest
              ? `${many ? `#${longest.job.job_id} ` : ""}${stageLabel(longest.stage.stage_id)} · ${duration(longest.stage.processing_ms ?? 0)}`
              : "—"
          }
        />
      </div>
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-1.5">
            단계별 처리 시간
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger asChild>
                  <button
                    type="button"
                    aria-label="처리 시간 정의"
                    className="text-muted-foreground hover:text-foreground"
                  >
                    <Info aria-hidden="true" className="size-4" />
                  </button>
                </TooltipTrigger>
                <TooltipContent className="max-w-72 leading-relaxed">
                  컴포넌트가 실제로 처리한 시간입니다. 대기열 · 검수 대기 · 재시도 간격은 빼고,
                  병렬로 겹친 구간은 한 번만 셉니다.
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
          </CardTitle>
        </CardHeader>
        <CardContent>
          <EChart option={option} height={many ? 380 : 340} onChartReady={onStageReady} />
        </CardContent>
      </Card>
      <Card>
        <CardContent className="overflow-x-auto">
          {many ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>작업</TableHead>
                  {stageIds.map((stageId) => (
                    <TableHead key={stageId}>
                      {drillable.has(stageId) ? (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="-ml-3"
                          onClick={() => onSelectStage(stageId)}
                        >
                          {stageLabel(stageId)} ›
                        </Button>
                      ) : (
                        stageLabel(stageId)
                      )}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobs.map((job, index) => (
                  <TableRow
                    key={job.job_id}
                    tabIndex={0}
                    className={ROW_CLASS}
                    onClick={() => onOpenJob(job.job_id, null)}
                    onKeyDown={onActivate(() => onOpenJob(job.job_id, null))}
                  >
                    <TableCell className="max-w-64 font-medium">
                      <span className="flex items-center gap-2">
                        <JobSwatch index={index} />
                        <span className="truncate">{jobName(job)}</span>
                      </span>
                    </TableCell>
                    {job.stages.map((stage) => (
                      <TableCell
                        key={stage.stage_id}
                        className="tabular-nums"
                        title={statusCell(stage)}
                        onClick={
                          drillable.has(stage.stage_id) && stage.processing_ms !== null
                            ? (event) => {
                                event.stopPropagation();
                                onOpenJob(job.job_id, stage.stage_id);
                              }
                            : undefined
                        }
                      >
                        {timeCell(stage, stage.processing_ms)}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>단계</TableHead>
                  <TableHead>처리 시간</TableHead>
                  <TableHead>Chunk 수</TableHead>
                  <TableHead>run 수</TableHead>
                  <TableHead>기록 상태</TableHead>
                  <TableHead>step 분석</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobs[0].stages.map((stage) => {
                  const canDrill = drillable.has(stage.stage_id);
                  return (
                    <TableRow
                      key={stage.stage_id}
                      tabIndex={canDrill ? 0 : undefined}
                      className={canDrill ? ROW_CLASS : undefined}
                      onClick={canDrill ? () => onSelectStage(stage.stage_id) : undefined}
                      onKeyDown={
                        canDrill ? onActivate(() => onSelectStage(stage.stage_id)) : undefined
                      }
                    >
                      <TableCell className="font-medium">{stageLabel(stage.stage_id)}</TableCell>
                      <TableCell className="tabular-nums">
                        {timeCell(stage, stage.processing_ms)}
                      </TableCell>
                      <TableCell>{chunkCell(stage)}</TableCell>
                      <TableCell>{stage.runs.toLocaleString()}</TableCell>
                      <TableCell>{statusCell(stage)}</TableCell>
                      <TableCell className="text-muted-foreground text-xs">
                        {canDrill
                          ? unitOf(stage.stage_id) === "chunk"
                            ? "Chunk 단위 ›"
                            : "문서 단위 ›"
                          : "step 기록 없음"}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/* ── 선택한 단계: step 별 처리 시간 ─────────────────────────────────── */

/** step 정렬. URL `sort` 값. */
export type StepSort = "order" | "p95";

interface StepAnalysisProps {
  stageId: string;
  points: TimingPoint[];
  onSelect: (step: string) => void;
  sort: StepSort;
  onSortChange: (sort: StepSort) => void;
  /** 실행 기록이 조회 한도에서 잘림. P95 를 참고값으로 표시. */
  truncated: boolean;
}

export function StepAnalysis({
  stageId,
  points,
  onSelect,
  sort,
  onSortChange,
  truncated,
}: StepAnalysisProps) {
  const unit = unitOf(stageId) === "chunk" ? "Chunk" : "문서";
  const total = useMemo(() => summarize(points), [points]);
  const stats = useMemo(() => {
    const ordered = stepStats(points);
    return sort === "p95" ? [...ordered].sort((a, b) => b.p95 - a.p95) : ordered;
  }, [points, sort]);
  const option = useMemo(() => stepComboOption(stats, unit), [stats, unit]);
  const onStepChartReady = useBandClick((index) => stats[index]?.step ?? null, onSelect);

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-4">
        <Stat label={`고유 ${unit} 수`} value={total.units.toLocaleString()} />
        <Stat label="실행 수" value={total.executions.toLocaleString()} />
        <Stat label="처리 시간 중앙값" value={seconds(total.median)} />
        <Stat
          label="P95"
          value={seconds(total.p95)}
          note={truncated ? REFERENCE_NOTE : undefined}
        />
      </div>
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>step 별 {unit} 처리 시간</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            <Select value={sort} onValueChange={(value) => onSortChange(value as StepSort)}>
              <SelectTrigger aria-label="step 정렬" size="sm">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="order">실행 순서</SelectItem>
                <SelectItem value="p95">P95 높은 순</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          <EChart option={option} height={360} onChartReady={onStepChartReady} />
        </CardContent>
      </Card>
      <Card>
        <CardContent className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Step</TableHead>
                <TableHead>{unit} 수</TableHead>
                <TableHead>실행 수</TableHead>
                <TableHead>중앙값</TableHead>
                <TableHead>P95</TableHead>
                <TableHead>최대</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {stats.map((row) => (
                <TableRow
                  key={row.step}
                  tabIndex={0}
                  className={ROW_CLASS}
                  onClick={() => onSelect(row.step)}
                  onKeyDown={onActivate(() => onSelect(row.step))}
                >
                  <TableCell className="font-medium">{row.step}</TableCell>
                  <TableCell>{row.units.toLocaleString()}</TableCell>
                  <TableCell>{row.executions.toLocaleString()}</TableCell>
                  <TableCell>{seconds(row.median)}</TableCell>
                  <TableCell>{seconds(row.p95)}</TableCell>
                  <TableCell>{seconds(row.max)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}

/* ── 선택한 step: 개별 실행 ──────────────────────────────────────────── */

interface ExecutionAnalysisProps {
  stageId: string;
  /** 선택한 step 의 실행. */
  points: TimingPoint[];
  /** 선택한 작업의 전체 실행. 타임라인이 같은 run 의 다른 step 막대를 그리는 재료. */
  allPoints: TimingPoint[];
  jobTitles: ReadonlyMap<number, string>;
  selected: string | null;
  onSelect: (point: TimingPoint) => void;
  view: ExecutionView;
  onViewChange: (view: ExecutionView) => void;
  /** 타임라인에 고른 run 시도(`run_id:attempt_seq`). 없으면 선택한 실행 또는 가장 느린 run. */
  runChoice: string | null;
  onRunChange: (run: string) => void;
  truncated: boolean;
}

/** 실행 화면의 차트 유형. URL `view` 값. */
export type ExecutionView = "timeline" | "start";

export function ExecutionAnalysis({
  stageId,
  points,
  allPoints,
  jobTitles,
  selected,
  onSelect,
  view,
  onViewChange,
  runChoice,
  onRunChange,
  truncated,
}: ExecutionAnalysisProps) {
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(LIST_PAGE);
  const many = jobTitles.size > 1;
  const unit = unitOf(stageId) === "chunk" ? "Chunk" : "문서";
  const step = points[0]?.step ?? "";
  const stats = useMemo(() => summarize(points), [points]);
  const stagePoints = useMemo(
    () => allPoints.filter((point) => point.stage === stageId),
    [allPoints, stageId],
  );
  const runStarts = useMemo(() => runStartsOf(stagePoints), [stagePoints]);
  const { dark } = useGraphPreferences();
  const theme = dark ? "dark" : "light";

  const scatterOption = useMemo(() => {
    const describe = (point: TimingPoint) =>
      `<div style="max-width:360px;line-height:1.6">${many ? `#${point.job_id} ${escapeHtml(jobTitles.get(point.job_id))}<br/>` : ""}<b>${escapeHtml(pointLabel(point))}</b><br/>
      처리 시간: ${seconds(point.duration_ms)}<br/>run: ${escapeHtml(point.run_id.slice(0, 8))} · 시도 ${point.attempt_seq}<br/>
      모델: ${escapeHtml(point.models === "UNRECORDED" ? "미기록" : point.models)}</div>`;
    const offsetOf = (point: TimingPoint) => {
      const start = epoch(point.started_at);
      const origin = runStarts.get(runKey(point));
      return Number.isFinite(start) && origin !== undefined ? (start - origin) / 1000 : null;
    };
    return resolveCssVars(
      startScatterOption(points, offsetOf, stats.p95, selected, executionKey, describe),
      theme,
    );
  }, [points, runStarts, stats.p95, selected, many, jobTitles, theme]);
  const untimed = points.filter((point) => !Number.isFinite(epoch(point.started_at))).length;

  // 타임라인 대상 run: 이 step 의 실행이 있는 run 을 가장 오래 걸린 실행 순으로.
  const runs = useMemo(() => {
    const slowest = new Map<string, TimingPoint>();
    for (const point of points) {
      const key = runKey(point);
      const current = slowest.get(key);
      if (!current || point.duration_ms > current.duration_ms) slowest.set(key, point);
    }
    return [...slowest].sort(([, a], [, b]) => b.duration_ms - a.duration_ms);
  }, [points]);
  const selectedRun = points.find((point) => executionKey(point) === selected);
  const activeRun =
    (runChoice && runs.some(([key]) => key === runChoice) ? runChoice : null) ??
    (selectedRun ? runKey(selectedRun) : null) ??
    runs[0]?.[0] ??
    null;
  const timeline = useMemo(() => {
    if (!activeRun) return null;
    const origin = runStarts.get(activeRun);
    if (origin === undefined) return null;
    const mine = stagePoints.filter((point) => runKey(point) === activeRun);
    // 행 순서: 보고 있는 step 의 처리 시간이 긴 순. 꼬리 Chunk 가 위에 오도록. 그 step 이 없는
    // 행은 아래, 같으면 Chunk 번호 순.
    const longest = new Map<string, number>();
    for (const point of mine) {
      if (point.step !== step) continue;
      const key = unitKey(point);
      longest.set(key, Math.max(longest.get(key) ?? 0, point.duration_ms));
    }
    const units = [...new Map(mine.map((point) => [unitKey(point), point])).values()].sort(
      (a, b) =>
        (longest.get(unitKey(b)) ?? -1) - (longest.get(unitKey(a)) ?? -1) ||
        (a.chunk_no ?? 0) - (b.chunk_no ?? 0) ||
        (a.section_piece ?? 0) - (b.section_piece ?? 0),
    );
    const rowOf = new Map(units.map((point, index) => [unitKey(point), index]));
    const spans: TimelineSpan[] = mine.flatMap((point) => {
      const start = epoch(point.started_at);
      const end = epoch(point.ended_at);
      return Number.isFinite(start) && Number.isFinite(end)
        ? [
            {
              row: rowOf.get(unitKey(point)) ?? 0,
              start: (start - origin) / 1000,
              end: (end - origin) / 1000,
              point,
            },
          ]
        : [];
    });
    const rows = units.map((point) =>
      point.chunk_no === null
        ? point.doc_name || point.doc_id
        : `Chunk ${point.chunk_no}${(point.section_piece ?? 1) > 1 ? `-${point.section_piece}` : ""}`,
    );
    return {
      rows,
      spans,
      option: resolveCssVars(
        timelineOption(rows, spans, step, stats.p95, selected, executionKey),
        theme,
      ),
    };
  }, [activeRun, runStarts, stagePoints, step, stats.p95, selected, theme]);

  const slowest = useMemo(() => {
    const query = search.trim().toLowerCase();
    return [...points]
      .filter(
        (point) =>
          !query ||
          [
            point.doc_name,
            point.doc_id,
            point.run_id,
            point.chunk_no?.toString(),
            `#${point.job_id}`,
            jobTitles.get(point.job_id),
          ]
            .filter(Boolean)
            .some((value) => value!.toLowerCase().includes(query)),
      )
      .sort((a, b) => b.duration_ms - a.duration_ms);
  }, [points, search, jobTitles]);
  const pickPoint = (params: Record<string, unknown>) => {
    const data = params.data as { point?: TimingPoint; span?: TimelineSpan } | undefined;
    const point = data?.point ?? data?.span?.point;
    if (point && point.step === step) onSelect(point);
  };

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-4">
        <Stat label={`고유 ${unit} 수`} value={stats.units.toLocaleString()} />
        <Stat
          label="실행 수"
          value={stats.executions.toLocaleString()}
          note={
            stats.executions > stats.units
              ? `재시도 ${(stats.executions - stats.units).toLocaleString()}건 포함`
              : "재시도 없음"
          }
        />
        <Stat label="처리 시간 중앙값" value={seconds(stats.median)} />
        <Stat
          label="P95"
          value={seconds(stats.p95)}
          note={truncated ? REFERENCE_NOTE : undefined}
        />
      </div>
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>{view === "start" ? "시작 시각 × 처리 시간" : "타임라인"}</CardTitle>
          <div className="flex flex-wrap items-center gap-2">
            {view === "timeline" && runs.length > 0 && (
              <Select value={activeRun ?? undefined} onValueChange={onRunChange}>
                <SelectTrigger aria-label="타임라인 run" size="sm" className="max-w-80">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {runs.map(([key, point]) => (
                    <SelectItem key={key} value={key}>
                      {many ? `#${point.job_id} · ` : ""}
                      {point.doc_name || point.doc_id} · 시도 {point.attempt_seq} · 최대{" "}
                      {seconds(point.duration_ms)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <Tabs value={view} onValueChange={(value) => onViewChange(value as ExecutionView)}>
              <TabsList aria-label="차트 유형">
                <TabsTrigger value="timeline">타임라인</TabsTrigger>
                <TabsTrigger value="start">시작 시각 × 처리 시간</TabsTrigger>
              </TabsList>
            </Tabs>
          </div>
        </CardHeader>
        <CardContent>
          {view === "start" ? (
            <>
              <EChart
                option={scatterOption}
                height={360}
                renderer="canvas"
                onEvents={{ click: pickPoint }}
              />
              {untimed > 0 && (
                <p className="text-muted-foreground text-xs">
                  시작 시각이 없는 실행 {untimed.toLocaleString()}건 제외
                </p>
              )}
            </>
          ) : timeline && timeline.spans.length ? (
            <EChart
              option={timeline.option}
              height={Math.min(TIMELINE_ROWS, timeline.rows.length) * 22 + 90}
              renderer="canvas"
              onEvents={{ click: pickPoint }}
            />
          ) : (
            <p className="text-muted-foreground py-8 text-center text-sm">
              이 run 에는 시작·종료 시각이 수집되지 않았습니다.
            </p>
          )}
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="flex flex-wrap items-center justify-between gap-3">
          <CardTitle>처리 시간이 긴 순</CardTitle>
          <Input
            aria-label="실행 검색"
            className="w-64"
            placeholder={`${many ? "작업 · " : ""}${unit === "Chunk" ? "Chunk 번호 · " : ""}문서 · run`}
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setLimit(LIST_PAGE);
            }}
          />
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                {many && <TableHead>작업</TableHead>}
                <TableHead>{unit}</TableHead>
                <TableHead>run · 시도</TableHead>
                <TableHead>모델</TableHead>
                <TableHead>처리 시간</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {slowest.slice(0, limit).map((point) => {
                const key = executionKey(point);
                return (
                  <TableRow
                    key={key}
                    tabIndex={0}
                    aria-selected={selected === key}
                    className={`${ROW_CLASS} ${selected === key ? "bg-muted" : ""}`}
                    onClick={() => onSelect(point)}
                    onKeyDown={onActivate(() => onSelect(point))}
                  >
                    {many && (
                      <TableCell className="max-w-48 truncate" title={jobTitles.get(point.job_id)}>
                        #{point.job_id} {jobTitles.get(point.job_id)}
                      </TableCell>
                    )}
                    <TableCell className="max-w-80 truncate font-medium" title={pointLabel(point)}>
                      {pointLabel(point)}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {point.run_id.slice(0, 8)} · {point.attempt_seq}
                    </TableCell>
                    <TableCell className="max-w-48 truncate text-xs" title={point.models}>
                      {point.models === "UNRECORDED" ? "미기록" : point.models}
                    </TableCell>
                    <TableCell>
                      {seconds(point.duration_ms)}{" "}
                      {point.duration_ms > stats.p95 && (
                        <TailBadge title={`P95 ${seconds(stats.p95)} 초과`} />
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          {!slowest.length && (
            <p className="text-muted-foreground py-4 text-sm">검색 조건에 맞는 실행이 없습니다.</p>
          )}
          {slowest.length > limit && (
            <Button
              variant="ghost"
              size="sm"
              className="mt-2"
              onClick={() => setLimit((value) => value + LIST_PAGE)}
            >
              {Math.min(LIST_PAGE, slowest.length - limit)}건 더 보기 ({limit.toLocaleString()} /{" "}
              {slowest.length.toLocaleString()})
            </Button>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

/* ── 실행 상세 패널 ─────────────────────────────────────────────────── */

interface ExecutionPanelProps {
  point: TimingPoint;
  jobTitle: string;
  /** 같은 step 실행들. 중앙값 · P95 기준. */
  stepPoints: TimingPoint[];
  /** 모델 필터와 무관한 선택 작업의 전체 실행. 연결 기록 탐색용. */
  allPoints: TimingPoint[];
  onClose: () => void;
  truncated: boolean;
}

export function ExecutionPanel({
  point,
  jobTitle,
  stepPoints,
  allPoints,
  onClose,
  truncated,
}: ExecutionPanelProps) {
  const stats = summarize(stepPoints);
  const place = standing(point, stepPoints);
  const unit = unitKey(point);
  const related = allPoints
    .filter(
      (other) =>
        unitKey(other) === unit &&
        other.stage === point.stage &&
        executionKey(other) !== executionKey(point),
    )
    .sort((a, b) => a.attempt_seq - b.attempt_seq || a.step_seq - b.step_seq);
  const isChunk = point.chunk_no !== null;

  return (
    <Card className="lg:sticky lg:top-4">
      <CardHeader className="flex flex-row items-start justify-between gap-2">
        <CardTitle className="text-base">{isChunk ? "Chunk 상세" : "문서 실행 상세"}</CardTitle>
        <Button size="icon-xs" variant="ghost" aria-label="상세 패널 닫기" onClick={onClose}>
          <X aria-hidden="true" />
        </Button>
      </CardHeader>
      <CardContent className="space-y-4 text-sm">
        <section className="space-y-1">
          <h3 className="text-muted-foreground text-xs font-medium">소속</h3>
          <p>
            작업:{" "}
            <Link className="text-primary hover:underline" href={`/jobs/${point.job_id}`}>
              #{point.job_id} {jobTitle}
            </Link>
          </p>
          <p className="break-all">문서: {point.doc_name || point.doc_id}</p>
          {isChunk && (
            <p>
              Chunk {point.chunk_no}
              {(point.section_piece ?? 1) > 1 ? ` · 분리 ${point.section_piece}` : ""}
              {point.section_id ? ` · 섹션 ${point.section_id}` : ""}
            </p>
          )}
        </section>
        <section className="space-y-1">
          <h3 className="text-muted-foreground text-xs font-medium">실행</h3>
          <p>
            {stageLabel(point.stage)} · {point.step}
          </p>
          <p>모델: {point.models === "UNRECORDED" ? "미기록" : point.models}</p>
          <p className="break-all font-mono text-xs">run {point.run_id}</p>
          <p>재시도 차수: {point.attempt_seq}</p>
        </section>
        <section className="space-y-1">
          <h3 className="text-muted-foreground text-xs font-medium">처리 시간</h3>
          <p className="text-lg font-semibold">
            {seconds(point.duration_ms)} {point.duration_ms > stats.p95 && <TailBadge />}
          </p>
          <p>
            {place.ratio === null ? "중앙값 대비 —" : `중앙값의 ${place.ratio.toFixed(1)}배`} · 같은
            step 실행의 {place.slowerThan.toFixed(0)}%보다 느림
          </p>
          <p className="text-muted-foreground text-xs">
            같은 step 중앙값 {seconds(stats.median)} · P95 {seconds(stats.p95)}
            {truncated ? ` (${REFERENCE_NOTE})` : ""}
          </p>
        </section>
        <section className="space-y-1">
          <h3 className="text-muted-foreground text-xs font-medium">상세 기록</h3>
          {related.length ? (
            <ul className="space-y-1">
              {related.map((other) => (
                <li key={executionKey(other)} className="flex justify-between gap-2">
                  <span className="truncate">
                    {other.step}
                    {other.attempt_seq !== point.attempt_seq && (
                      <span className="text-muted-foreground"> · 시도 {other.attempt_seq}</span>
                    )}
                  </span>
                  <span className="shrink-0 tabular-nums">{seconds(other.duration_ms)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground text-xs">
              연결할 수 있는 다른 step 기록이 없습니다.
            </p>
          )}
        </section>
      </CardContent>
    </Card>
  );
}
