"use client";

import { useQuery } from "@tanstack/react-query";
import dayjs from "dayjs";
import { CalendarDays, ChevronRight, Info, Loader2, RotateCcw } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMemo, useState } from "react";
import type { DateRange } from "react-day-picker";

import { PageHeader } from "@/components/ardp/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Card, CardContent } from "@/components/ui/card";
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
import { MAX_TIMING_JOBS, type TimingPoint } from "@/lib/api/performance";
import { jobTimingsQueryOptions, timingJobsQueryOptions } from "@/lib/queries/performance";

import { executionKey, modelsOf, stageLabel } from "./timing-stats";
import {
  ExecutionAnalysis,
  ExecutionPanel,
  JobList,
  StageOverview,
  StepAnalysis,
  type ExecutionView,
  type StepSort,
} from "./timing-views";

const ALL_MODELS = "__all__";

type Range = { from: string; to: string };

/** 한국 시간 오늘을 끝으로 하는 `days` 일. */
function recentDays(days: number): Range {
  const today = dayjs(
    new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date()),
  );
  return {
    from: today.subtract(days - 1, "day").format("YYYY-MM-DD"),
    to: today.format("YYYY-MM-DD"),
  };
}

const PRESETS = [
  { label: "오늘", days: 1 },
  { label: "7일", days: 7 },
  { label: "14일", days: 14 },
] as const;

function localDate(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

/** URL 의 `jobs=1,2,3`. 잘못된 값은 버리고 중복 없이 정렬. */
function parseJobIds(value: string | null): number[] {
  const ids = (value ?? "")
    .split(",")
    .map(Number)
    .filter((id) => Number.isInteger(id) && id > 0);
  return [...new Set(ids)].sort((a, b) => a - b).slice(0, MAX_TIMING_JOBS);
}

/**
 * 처리 시간 분석 화면. `작업 선택 → 단계별 시간 → step 별 처리 시간 → 개별 실행` 순서의
 * drill-down. 작업을 여러 개 고르면 단계 시간은 작업끼리 비교하고, 하위 단계는 실행 기록을 합쳐 봄.
 *
 * @remarks
 * 탐색 위치(기간 · 작업 · 단계 · step)와 보기 설정(모델 · 정렬 · 차트 유형 · run)은
 * URL 에 보관해 링크로 같은 화면 공유 가능. 탐색 위치는 기록을 남겨 뒤로 가기로 복귀하고, 보기
 * 설정은 기록 없이 교체. 비교 중에 작업 하나로 들어가면
 * 비교하던 작업 목록을 `compare` 로 남겨 경로에서 비교 화면으로 복귀 가능. 브라우저 뒤로 가기로 이전
 * 단계에 돌아가고, 정렬 · 모델 같은 화면 state 는 컴포넌트가 유지돼 그대로 남음.
 * 설계는 `docs/design/chart.md`.
 */
export function PerformanceDashboard() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  const fallback = recentDays(7);
  const range: Range = {
    from: params.get("from") ?? fallback.from,
    to: params.get("to") ?? fallback.to,
  };
  const jobIds = useMemo(() => parseJobIds(params.get("jobs")), [params]);
  const compareIds = useMemo(() => parseJobIds(params.get("compare")), [params]);
  const stageParam = params.get("stage");
  const stepParam = params.get("step");
  const model = params.get("model") ?? ALL_MODELS;
  const sort: StepSort = params.get("sort") === "p95" ? "p95" : "order";
  const view: ExecutionView = params.get("view") === "start" ? "start" : "timeline";
  const runChoice = params.get("run");

  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [jobSearch, setJobSearch] = useState("");
  const [jobPickerOpen, setJobPickerOpen] = useState(false);
  const [draftJobs, setDraftJobs] = useState<number[]>([]);
  const [rangeOpen, setRangeOpen] = useState(false);
  const [draftRange, setDraftRange] = useState<DateRange | undefined>();

  const urlWith = (next: Record<string, string | null>) => {
    const query = new URLSearchParams(params);
    for (const [key, value] of Object.entries(next)) {
      if (value === null) query.delete(key);
      else query.set(key, value);
    }
    const text = query.toString();
    return text ? `${pathname}?${text}` : pathname;
  };
  const navigate = (next: Record<string, string | null>) =>
    router.push(urlWith(next), { scroll: false });
  /** 보기 설정 변경. 뒤로 가기 기록을 남기지 않음. */
  const setView = (next: Record<string, string | null>) =>
    router.replace(urlWith(next), { scroll: false });
  const selectJobs = (ids: number[]) => {
    setSelectedKey(null);
    setJobPickerOpen(false);
    const sorted = [...new Set(ids)].sort((a, b) => a - b).slice(0, MAX_TIMING_JOBS);
    navigate({
      jobs: sorted.length ? sorted.join(",") : null,
      compare: null,
      stage: null,
      step: null,
    });
  };
  /** 비교 중인 작업 하나로 진입. 비교 목록은 `compare` 로 보관. */
  const openJob = (jobId: number, stageId: string | null) => {
    setSelectedKey(null);
    navigate({
      jobs: String(jobId),
      compare: activeJobs.length > 1 ? activeJobs.join(",") : null,
      stage: stageId,
      step: null,
    });
  };
  /** 비교 화면으로 복귀. */
  const backToCompare = () => {
    setSelectedKey(null);
    navigate({
      jobs: compareIds.join(","),
      compare: null,
      stage: null,
      step: null,
    });
  };
  const selectStage = (stageId: string | null) => {
    setSelectedKey(null);
    navigate({ stage: stageId, step: null, run: null });
  };
  const selectStep = (step: string | null) => {
    setSelectedKey(null);
    navigate({ step, run: null });
  };
  const reset = () => {
    setSelectedKey(null);
    setJobSearch("");
    router.push(pathname, { scroll: false });
  };

  const jobsQuery = useQuery(timingJobsQueryOptions(range.from, range.to));
  const jobs = useMemo(() => jobsQuery.data?.jobs ?? [], [jobsQuery.data]);
  const notices: string[] = [];

  // 기간을 바꿔 선택한 작업이 목록에서 사라지면 그 작업을 빼고, 모두 사라지면 목록 단계로 이동.
  const activeJobs = useMemo(
    () =>
      jobsQuery.isSuccess ? jobIds.filter((id) => jobs.some((job) => job.job_id === id)) : jobIds,
    [jobIds, jobs, jobsQuery.isSuccess],
  );
  const returnable =
    activeJobs.length === 1 && compareIds.length > 1 && compareIds.includes(activeJobs[0]);
  const dropped = jobIds.filter((id) => !activeJobs.includes(id));
  if (dropped.length) {
    notices.push(
      activeJobs.length
        ? `작업 ${dropped.map((id) => `#${id}`).join(", ")}은 선택한 기간에 처리 기록이 없어 제외했습니다.`
        : "선택한 작업이 모두 기간 밖이라 작업 목록으로 돌아왔습니다.",
    );
  }

  const timingQuery = useQuery(jobTimingsQueryOptions(activeJobs));
  const timing = activeJobs.length ? timingQuery.data : undefined;
  const selectedTitles = useMemo(
    () => new Map((timing?.jobs ?? []).map((job) => [job.job_id, job.title])),
    [timing?.jobs],
  );
  const jobTitle = (id: number) =>
    selectedTitles.get(id) ?? jobs.find((job) => job.job_id === id)?.title ?? "";

  const drillable = useMemo(
    () => new Set((timing?.points ?? []).map((point) => point.stage)),
    [timing?.points],
  );
  const stageKnown = stageParam !== null && drillable.has(stageParam);
  if (timing && stageParam && !stageKnown) {
    notices.push(
      `${stageLabel(stageParam)} 단계에는 step 기록이 없어 단계별 시간으로 돌아왔습니다.`,
    );
  }
  const rawStagePoints = useMemo(
    () => (stageKnown ? (timing?.points ?? []).filter((point) => point.stage === stageParam) : []),
    [timing?.points, stageKnown, stageParam],
  );
  const models = useMemo(
    () => [...new Set(rawStagePoints.flatMap(modelsOf))].sort(),
    [rawStagePoints],
  );
  const activeModel = models.includes(model) ? model : ALL_MODELS;
  const stagePoints = useMemo(
    () =>
      activeModel === ALL_MODELS
        ? rawStagePoints
        : rawStagePoints.filter((point) => modelsOf(point).includes(activeModel)),
    [rawStagePoints, activeModel],
  );
  const modelEmptied = stageKnown && rawStagePoints.length > 0 && stagePoints.length === 0;
  if (modelEmptied) {
    notices.push(
      `선택한 모델의 ${stageLabel(stageParam ?? "")} 기록이 없어 단계별 시간으로 돌아왔습니다.`,
    );
  }
  const activeStage = stageKnown && !modelEmptied ? stageParam : null;

  const stepPoints = useMemo(
    () => (activeStage && stepParam ? stagePoints.filter((point) => point.step === stepParam) : []),
    [activeStage, stepParam, stagePoints],
  );
  if (activeStage && stepParam && !stepPoints.length) {
    notices.push(`현재 조건에 '${stepParam}' step 기록이 없어 단계 분석으로 돌아왔습니다.`);
  }
  const activeStep = stepPoints.length ? stepParam : null;
  const selectedPoint: TimingPoint | undefined = activeStep
    ? stepPoints.find((point) => executionKey(point) === selectedKey)
    : undefined;
  if (activeStep && selectedKey && !selectedPoint) {
    notices.push("선택한 실행이 현재 조건에 없어 상세 패널을 닫았습니다.");
  }

  const filteredJobs = jobs.filter((job) =>
    `${job.job_id} ${job.title}`.toLowerCase().includes(jobSearch.trim().toLowerCase()),
  );
  const loading = jobsQuery.isPending || (activeJobs.length > 0 && timingQuery.isFetching);
  const jobLabel =
    activeJobs.length === 0
      ? `작업 선택 (${jobs.length})`
      : activeJobs.length === 1
        ? `#${activeJobs[0]} · ${jobTitle(activeJobs[0])}`
        : `작업 ${activeJobs.length}개`;

  return (
    <div className="space-y-5">
      <PageHeader
        title="처리 시간 분석"
        path={[{ label: "Dashboard", href: "/" }, { label: "Performance" }]}
      />

      <Card>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="space-y-1">
            <span className="block text-sm font-medium">기간</span>
            <Popover
              open={rangeOpen}
              onOpenChange={(open) => {
                setRangeOpen(open);
                if (open) setDraftRange({ from: localDate(range.from), to: localDate(range.to) });
              }}
            >
              <PopoverTrigger asChild>
                <Button variant="outline" aria-label="기간 선택">
                  <CalendarDays className="size-4" />
                  {range.from} ~ {range.to}
                </Button>
              </PopoverTrigger>
              <PopoverContent align="start" className="w-auto space-y-3 p-0">
                <div className="flex gap-2 px-3 pt-3">
                  {PRESETS.map((preset) => (
                    <Button
                      key={preset.days}
                      size="sm"
                      variant="outline"
                      onClick={() => {
                        const next = recentDays(preset.days);
                        navigate({ from: next.from, to: next.to });
                        setRangeOpen(false);
                      }}
                    >
                      {preset.label}
                    </Button>
                  ))}
                </div>
                <Calendar
                  mode="range"
                  selected={draftRange}
                  onSelect={setDraftRange}
                  numberOfMonths={2}
                  defaultMonth={draftRange?.from}
                  timeZone="Asia/Seoul"
                />
                <div className="flex items-center justify-between gap-2 border-t px-3 pb-3 pt-2">
                  <span className="text-muted-foreground text-xs">처리 완료일 · 한국 시간</span>
                  <Button
                    size="sm"
                    disabled={!draftRange?.from || !draftRange?.to}
                    onClick={() => {
                      if (!draftRange?.from || !draftRange.to) return;
                      navigate({
                        from: dayjs(draftRange.from).format("YYYY-MM-DD"),
                        to: dayjs(draftRange.to).format("YYYY-MM-DD"),
                      });
                      setRangeOpen(false);
                    }}
                  >
                    적용
                  </Button>
                </div>
              </PopoverContent>
            </Popover>
          </div>

          <div className="space-y-1">
            <span className="block text-sm font-medium">작업</span>
            <Popover
              open={jobPickerOpen}
              onOpenChange={(open) => {
                setJobPickerOpen(open);
                if (open) setDraftJobs(activeJobs);
              }}
            >
              <PopoverTrigger asChild>
                <Button variant="outline" aria-label="작업 검색·선택" className="max-w-80">
                  {jobsQuery.isPending && (
                    <Loader2 aria-hidden="true" className="size-4 animate-spin" />
                  )}
                  <span className="truncate">{jobLabel}</span>
                </Button>
              </PopoverTrigger>
              <PopoverContent align="start" className="w-80 space-y-2">
                <Input
                  aria-label="작업 검색"
                  placeholder="작업 번호 또는 이름"
                  value={jobSearch}
                  onChange={(event) => setJobSearch(event.target.value)}
                />
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      setDraftJobs((current) =>
                        [...new Set([...current, ...filteredJobs.map((job) => job.job_id)])].slice(
                          0,
                          MAX_TIMING_JOBS,
                        ),
                      )
                    }
                  >
                    보이는 작업 모두 선택
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setDraftJobs([])}>
                    모두 해제
                  </Button>
                </div>
                <div className="max-h-64 space-y-1 overflow-y-auto">
                  {filteredJobs.map((job) => {
                    const on = draftJobs.includes(job.job_id);
                    return (
                      <label
                        key={job.job_id}
                        className="hover:bg-muted flex cursor-pointer items-start gap-2 rounded px-2 py-1.5 text-sm"
                      >
                        <Checkbox
                          checked={on}
                          disabled={!on && draftJobs.length >= MAX_TIMING_JOBS}
                          onCheckedChange={(value) =>
                            setDraftJobs((current) =>
                              value === true
                                ? [...current, job.job_id]
                                : current.filter((id) => id !== job.job_id),
                            )
                          }
                        />
                        <span className="min-w-0 break-words">
                          #{job.job_id} · {job.title}
                        </span>
                      </label>
                    );
                  })}
                  {!filteredJobs.length && (
                    <p className="text-muted-foreground px-2 py-1.5 text-sm">
                      맞는 작업이 없습니다.
                    </p>
                  )}
                </div>
                <div className="flex items-center justify-between gap-2 border-t pt-2">
                  <span className="text-muted-foreground text-xs">
                    {draftJobs.length}개 선택 · 최대 {MAX_TIMING_JOBS}개
                  </span>
                  <Button size="sm" onClick={() => selectJobs(draftJobs)}>
                    적용
                  </Button>
                </div>
              </PopoverContent>
            </Popover>
          </div>

          {activeStage && models.length > 0 && (
            <div className="space-y-1">
              <span className="block text-sm font-medium">모델</span>
              <Select
                value={activeModel}
                onValueChange={(value) => setView({ model: value === ALL_MODELS ? null : value })}
              >
                <SelectTrigger aria-label="모델" className="max-w-80">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={ALL_MODELS}>전체</SelectItem>
                  {models.map((name) => (
                    <SelectItem key={name} value={name}>
                      {name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          )}

          <Button variant="ghost" onClick={reset}>
            <RotateCcw aria-hidden="true" className="size-4" />
            초기화
          </Button>
        </CardContent>
      </Card>

      <nav aria-label="분석 경로" className="flex flex-wrap items-center gap-1 text-sm">
        <Button size="sm" variant="ghost" onClick={() => selectJobs([])}>
          전체 작업
        </Button>
        {returnable && (
          <>
            <ChevronRight aria-hidden="true" className="text-muted-foreground size-4" />
            <Button size="sm" variant="ghost" onClick={backToCompare}>
              작업 {compareIds.length}개 비교
            </Button>
          </>
        )}
        {activeJobs.length > 0 && (
          <>
            <ChevronRight aria-hidden="true" className="text-muted-foreground size-4" />
            <Button size="sm" variant="ghost" onClick={() => selectStage(null)}>
              {activeJobs.length === 1 ? `작업 #${activeJobs[0]}` : `작업 ${activeJobs.length}개`}
            </Button>
          </>
        )}
        {activeStage && (
          <>
            <ChevronRight aria-hidden="true" className="text-muted-foreground size-4" />
            <Button size="sm" variant="ghost" onClick={() => selectStep(null)}>
              {stageLabel(activeStage)}
            </Button>
          </>
        )}
        {activeStep && (
          <>
            <ChevronRight aria-hidden="true" className="text-muted-foreground size-4" />
            <span className="px-3 font-medium">{activeStep}</span>
          </>
        )}
        {loading && (
          <span role="status" className="text-primary ml-2 inline-flex items-center gap-1 text-xs">
            <Loader2 aria-hidden="true" className="size-3.5 animate-spin" />
            불러오는 중
          </span>
        )}
      </nav>

      {notices.map((notice) => (
        <p
          key={notice}
          role="status"
          className="text-muted-foreground flex items-center gap-2 text-sm"
        >
          <Info aria-hidden="true" className="size-4 shrink-0" />
          {notice}
        </p>
      ))}

      {timing?.truncated && (
        <Badge variant="outline" title="실행 기록이 50,000건을 넘어 일부만 조회했습니다">
          일부 데이터 기준
        </Badge>
      )}

      <div
        aria-busy={loading}
        className={`transition-opacity ${loading && (timing || activeJobs.length === 0) ? "opacity-60" : ""}`}
      >
        {activeJobs.length === 0 ? (
          jobsQuery.isError ? (
            <ErrorCard message={jobsQuery.error.message} />
          ) : jobsQuery.isSuccess ? (
            <JobList
              jobs={jobs}
              onOpen={(id) => selectJobs([id])}
              onAnalyze={(ids) => selectJobs(ids)}
            />
          ) : (
            <PendingCard text="기간 내 작업 목록을 불러오는 중입니다." />
          )
        ) : timingQuery.isError && !timing ? (
          <ErrorCard message={timingQuery.error.message} />
        ) : !timing ? (
          <PendingCard text="작업의 처리 시간을 불러오는 중입니다." />
        ) : !timing.jobs.length ? (
          <PendingCard text="선택한 작업을 찾을 수 없습니다." />
        ) : !activeStage ? (
          <StageOverview
            jobs={timing.jobs}
            drillable={drillable}
            onSelectStage={selectStage}
            onOpenJob={openJob}
          />
        ) : !activeStep ? (
          <StepAnalysis
            stageId={activeStage}
            points={stagePoints}
            onSelect={selectStep}
            sort={sort}
            onSortChange={(next) => setView({ sort: next === "order" ? null : next })}
            truncated={timing.truncated}
          />
        ) : (
          <div
            className={
              selectedPoint ? "grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]" : ""
            }
          >
            <ExecutionAnalysis
              stageId={activeStage}
              points={stepPoints}
              allPoints={timing.points}
              jobTitles={selectedTitles}
              selected={selectedPoint ? selectedKey : null}
              onSelect={(point) => setSelectedKey(executionKey(point))}
              view={view}
              onViewChange={(next) => setView({ view: next === "timeline" ? null : next })}
              runChoice={runChoice}
              onRunChange={(run) => setView({ run })}
              truncated={timing.truncated}
            />
            {selectedPoint && (
              <ExecutionPanel
                point={selectedPoint}
                jobTitle={jobTitle(selectedPoint.job_id)}
                stepPoints={stepPoints}
                allPoints={timing.points}
                onClose={() => setSelectedKey(null)}
                truncated={timing.truncated}
              />
            )}
          </div>
        )}
      </div>
    </div>
  );
}

function PendingCard({ text }: { text: string }) {
  return (
    <Card>
      <CardContent className="text-muted-foreground flex items-center gap-2 text-sm">
        <Loader2 aria-hidden="true" className="size-4 animate-spin" />
        {text}
      </CardContent>
    </Card>
  );
}

function ErrorCard({ message }: { message: string }) {
  return (
    <Card>
      <CardContent role="alert" className="text-destructive text-sm">
        조회에 실패했습니다. {message}
      </CardContent>
    </Card>
  );
}
