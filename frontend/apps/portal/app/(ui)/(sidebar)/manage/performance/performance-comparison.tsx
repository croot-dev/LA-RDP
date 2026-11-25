"use client";

import { useQuery } from "@tanstack/react-query";
import dayjs from "dayjs";
import { Check, Loader2, RefreshCw } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { DataTable } from "@/components/ardp/data-table";
import { PageHeader } from "@/components/ardp/page-header";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import { formatWhen } from "@/lib/format";
import { jobTimingsQueryOptions, timingJobsQueryOptions } from "@/lib/queries/performance";
import { cn } from "@/lib/utils";
import { ComparisonChart } from "./comparison-chart";
import {
  JOB_OPTIONS,
  JobDetailCard,
  JobDocuments,
  jobDuration,
  jobStateView,
} from "./job-list-cells";
import { stageLabel } from "./timing-stats";

/** 목록에 나오는 작업 상태. 필터 버튼 순서. */
const STATUSES = ["DONE", "FAILED", "STANDBY", "CANCELED"] as const;

export function PerformanceDashboard({ chartPage = false }: { chartPage?: boolean }) {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
  const from = params.get("from") ?? dayjs(today).subtract(6, "day").format("YYYY-MM-DD");
  const to = params.get("to") ?? today;
  const selected = [
    ...new Set(
      (params.get("jobs") ?? "")
        .split(",")
        .map(Number)
        .filter((id) => Number.isInteger(id) && id > 0),
    ),
  ];
  // `status=DONE,FAILED`. 없거나 모르는 값만 있으면 전체 상태.
  const statuses = STATUSES.filter((value) =>
    (params.get("status") ?? "").split(",").includes(value),
  );
  const fileId = params.get("file");
  const stepParam = params.get("step");
  const stage = ["ingest", "extract", "semantic", "relation", "package"].includes(
    params.get("stage") ?? "",
  )
    ? params.get("stage")!
    : "extract";
  const unit = stage === "semantic" && params.get("unit") === "chunk" ? "chunk" : "file";
  const boxPlot = params.get("chart") === "box";
  const [search, setSearch] = useState("");
  const [fileSearch, setFileSearch] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const [slowFirst, setSlowFirst] = useState(false);
  const navigate = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(patch)) {
      if (value === null) next.delete(key);
      else next.set(key, value);
    }
    router.push(`${pathname}?${next}`, { scroll: false });
  };
  /** 상태 하나를 켜고 끔. 전부 켜지면 전체 상태로 정리. */
  const toggleStatus = (value: (typeof STATUSES)[number]) => {
    const next = statuses.includes(value)
      ? statuses.filter((item) => item !== value)
      : STATUSES.filter((item) => item === value || statuses.includes(item));
    setPage(1);
    navigate({
      status: next.length && next.length < STATUSES.length ? next.join(",") : null,
      file: null,
    });
  };
  const select = (ids: number[]) => {
    setFileSearch("");
    navigate({ jobs: ids.length ? [...new Set(ids)].join(",") : null, job: null, file: null });
  };
  const openChart = (ids: number[]) => {
    const next = new URLSearchParams(params);
    next.set("from", from);
    next.set("to", to);
    next.delete("view");
    next.delete("job");
    if (ids.length) next.set("jobs", ids.join(","));
    else next.delete("jobs");
    next.delete("file");
    router.push(`/manage/performance/chart?${next}`);
  };
  const backToList = () => {
    const next = new URLSearchParams(params);
    next.delete("file");
    next.delete("unit");
    next.delete("view");
    next.delete("job");
    router.push(`/manage/performance?${next}`);
  };
  const validRange = Boolean(from && to && from <= to);
  const listQuery = useQuery({ ...timingJobsQueryOptions(from, to), enabled: validRange });
  const jobs = (listQuery.data?.jobs ?? []).filter(
    (job) => !statuses.length || statuses.some((value) => value === job.status),
  );
  const validIds = selected.filter((id) => jobs.some((job) => job.job_id === id));
  const comparisonIds = (validIds.length ? validIds : jobs.map((job) => job.job_id)).sort(
    (a, b) => a - b,
  );
  const focusedJob = Number(params.get("job"));
  const activeIds = chartPage && comparisonIds.includes(focusedJob) ? [focusedJob] : comparisonIds;
  const single = activeIds.length === 1;
  const stageView = params.get("view") !== "step";
  // 전체 단계 보기도 Stage 를 step 으로 펼치므로 step 기록을 항상 조회.
  const timingQuery = useQuery(jobTimingsQueryOptions(chartPage ? activeIds : [], true));
  const timing = timingQuery.data;
  const allPoints = timing?.points ?? [];
  // 관계 분석은 Job 단위 run 하나라 `doc_id` 가 없음. 문서 선택 · 단위 전환 대상에서 제외.
  const jobLevelStage = stage === "relation";
  // 문서 선택은 문서명 단위. 같은 이름의 문서(작업이 다르거나 다시 수집한 것)는 하나로 묶음.
  const docGroups = new Map<string, Set<string>>();
  for (const point of allPoints) {
    if (!point.doc_id) continue;
    const name = point.doc_name || point.doc_id;
    docGroups.set(name, (docGroups.get(name) ?? new Set()).add(`${point.job_id}:${point.doc_id}`));
  }
  const docs = [...docGroups].map(([name, ids]) => [name, ids.size] as const);
  const activeFile =
    !stageView && !jobLevelStage && fileId && docGroups.has(fileId) ? fileId : null;
  const fileOf = (point: { doc_id: string; doc_name: string | null }) =>
    point.doc_name || point.doc_id;
  const points = allPoints
    .filter((point) => point.stage === stage)
    .filter(
      (point) =>
        !fileSearch ||
        `${point.doc_name} ${point.doc_id}`
          .toLocaleLowerCase()
          .includes(fileSearch.toLocaleLowerCase()),
    );
  // 고른 step 이 현재 Stage 기록에 없으면(Stage 를 바꾼 경우 등) step 선택 해제.
  const activeStep =
    !stageView && stepParam && points.some((point) => point.step === stepParam) ? stepParam : null;
  const visibleJobs = jobs.filter((job) =>
    `${job.job_id} ${job.title}`.toLocaleLowerCase().includes(search.toLocaleLowerCase()),
  );
  // 기본은 작업 번호 순. 처리시간 정렬을 켜면 느린 작업부터.
  visibleJobs.sort((a, b) =>
    slowFirst ? (b.processing_ms ?? -1) - (a.processing_ms ?? -1) : a.job_id - b.job_id,
  );
  const currentPage = Math.min(page, Math.max(1, Math.ceil(visibleJobs.length / size)));
  const visibleIds = visibleJobs.map((job) => job.job_id);
  const visibleSelected = visibleIds.filter((id) => validIds.includes(id)).length;
  const displayedPoints = points.filter(
    (p) =>
      (!activeFile || fileOf(p) === activeFile) &&
      (unit === "file" ? p.chunk_no === null || p.stage === "semantic" : p.chunk_no !== null),
  );

  return (
    <div className="space-y-5">
      <PageHeader
        title={chartPage ? "처리 시간 차트" : "처리 시간 분석"}
        description="작업별 Stage 시간과 문서·청크별 Step 시간을 비교합니다."
        path={[{ label: "Manage" }, { label: "Performance" }]}
      />
      {chartPage && (
        <div className="flex items-center gap-3">
          <Button variant="outline" onClick={backToList}>
            작업 목록
          </Button>
          <span className="text-muted-foreground text-sm">
            {from} ~ {to} ·{" "}
            {statuses.length
              ? statuses.map((value) => jobStateView(value).label).join(" · ")
              : "전체 상태"}
          </span>
          <span className="text-muted-foreground ml-auto text-xs">
            {timingQuery.dataUpdatedAt
              ? `조회 ${formatWhen(new Date(timingQuery.dataUpdatedAt).toISOString())}`
              : null}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={listQuery.isFetching || timingQuery.isFetching}
            onClick={() => {
              void listQuery.refetch();
              void timingQuery.refetch();
            }}
          >
            <RefreshCw
              className={cn(
                "size-4",
                (listQuery.isFetching || timingQuery.isFetching) && "animate-spin",
              )}
            />
            {listQuery.error || timingQuery.error ? "다시 시도" : "갱신"}
          </Button>
        </div>
      )}
      {chartPage && listQuery.isPending && <p role="status">작업 정보를 불러오는 중…</p>}
      {chartPage && listQuery.error && (
        <p role="alert" className="text-destructive">
          {listQuery.error.message}
        </p>
      )}
      {chartPage && listQuery.isSuccess && !activeIds.length && (
        <p className="text-muted-foreground py-12 text-center">조건에 맞는 작업이 없습니다.</p>
      )}
      {!chartPage && (
        <section className="bg-card space-y-4 rounded-xl border p-5">
          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1 text-sm">
              시작일
              <Input
                type="date"
                value={from}
                max={to}
                onChange={(e) => {
                  setPage(1);
                  navigate({ from: e.target.value, file: null });
                }}
              />
            </label>
            <label className="space-y-1 text-sm">
              종료일
              <Input
                type="date"
                value={to}
                min={from}
                onChange={(e) => {
                  setPage(1);
                  navigate({ to: e.target.value, file: null });
                }}
              />
            </label>
            <div className="max-w-full overflow-x-auto">
              <ButtonGroup aria-label="작업 상태 (여러 개 선택 가능)">
                <Button
                  variant="outline"
                  size="sm"
                  aria-pressed={!statuses.length}
                  className={!statuses.length ? "border-primary bg-secondary" : undefined}
                  onClick={() => {
                    setPage(1);
                    navigate({ status: null, file: null });
                  }}
                >
                  전체
                </Button>
                {STATUSES.map((value) => {
                  const on = statuses.includes(value);
                  return (
                    <Button
                      key={value}
                      variant="outline"
                      size="sm"
                      aria-pressed={on}
                      className={on ? "border-primary bg-secondary" : undefined}
                      onClick={() => toggleStatus(value)}
                    >
                      {on && <Check aria-hidden="true" className="size-3.5" />}
                      {jobStateView(value).label}
                    </Button>
                  );
                })}
              </ButtonGroup>
            </div>
            <Input
              className="w-full sm:ml-auto sm:w-64"
              placeholder="작업 ID 또는 이름 검색"
              aria-label="작업 검색"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
          </div>
          {!validRange && (
            <p role="alert" className="text-destructive text-sm">
              기간을 확인해 주세요.
            </p>
          )}
          {listQuery.error && (
            <p role="alert" className="text-destructive text-sm">
              {listQuery.error.message}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span>
              작업 {jobs.length}개 · {validIds.length ? `${validIds.length}개 선택` : "전체 비교"}
            </span>
            {selected.length > 0 && (
              <Button variant="ghost" size="sm" onClick={() => select([])}>
                선택 해제
              </Button>
            )}
            <Button
              className="ml-auto"
              disabled={!activeIds.length || listQuery.isFetching || !validRange}
              onClick={() => openChart(validIds)}
            >
              {validIds.length ? "선택 작업 차트 보기" : "전체 작업 차트 보기"}
            </Button>
          </div>
          {listQuery.isSuccess && validIds.length !== selected.length && (
            <p role="status" className="text-muted-foreground text-sm">
              기간·상태 범위를 벗어난 작업은 비교에서 제외했습니다.
            </p>
          )}
          <DataTable
            rows={visibleJobs.slice((currentPage - 1) * size, currentPage * size)}
            rowKey={(job) => job.job_id}
            columnCount={8}
            isPending={listQuery.isPending}
            empty="조건에 맞는 작업이 없습니다."
            head={
              <>
                <TableHead className="w-10">
                  <Checkbox
                    aria-label={search ? "검색 결과 전체 선택" : "목록 전체 선택"}
                    title={`${search ? "검색 결과" : "목록"} ${visibleIds.length}개 전체 선택`}
                    disabled={!visibleIds.length}
                    checked={
                      visibleIds.length > 0 && visibleSelected === visibleIds.length
                        ? true
                        : visibleSelected
                          ? "indeterminate"
                          : false
                    }
                    onCheckedChange={(checked) =>
                      select(
                        checked === true
                          ? [...validIds, ...visibleIds]
                          : validIds.filter((id) => !visibleIds.includes(id)),
                      )
                    }
                  />
                </TableHead>
                <TableHead>작업</TableHead>
                <TableHead>상태</TableHead>
                <TableHead>처리 문서</TableHead>
                <TableHead>Chunk 수</TableHead>
                <TableHead>작업 옵션</TableHead>
                <TableHead>시작 시각</TableHead>
                <TableHead>
                  <Button size="sm" variant="ghost" onClick={() => setSlowFirst(!slowFirst)}>
                    처리시간 {slowFirst ? "↓" : "↕"}
                  </Button>
                </TableHead>
              </>
            }
            renderRow={(job) => (
              <>
                <TableCell>
                  <Checkbox
                    aria-label={`작업 ${job.job_id} 선택`}
                    checked={validIds.includes(job.job_id)}
                    onCheckedChange={(checked) =>
                      select(
                        checked
                          ? [...validIds, job.job_id]
                          : validIds.filter((id) => id !== job.job_id),
                      )
                    }
                  />
                </TableCell>
                <TableCell className="max-w-72">
                  <JobDetailCard job={job}>
                    <button
                      className="block max-w-full truncate text-left font-medium hover:underline"
                      onClick={() => openChart([job.job_id])}
                    >
                      {job.title}
                    </button>
                  </JobDetailCard>
                  <span className="text-muted-foreground text-xs">#{job.job_id}</span>
                </TableCell>
                <TableCell>
                  <StatusBadge tone={jobStateView(job.status).tone}>
                    {jobStateView(job.status).label}
                  </StatusBadge>
                </TableCell>
                <TableCell className="whitespace-nowrap">
                  <JobDocuments job={job} />
                </TableCell>
                <TableCell className="tabular-nums">
                  {job.chunk_count?.toLocaleString() ?? "기록없음"}
                </TableCell>
                <TableCell className="max-w-56">
                  <span className="block truncate">
                    {Object.entries(JOB_OPTIONS)
                      .filter(([key]) => job.parameters?.[key] === true)
                      .map(([, label]) => label)
                      .join(" · ") || "—"}
                  </span>
                </TableCell>
                <TableCell className="whitespace-nowrap text-xs">
                  {formatWhen(job.started_at)}
                </TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">{jobDuration(job)}</TableCell>
              </>
            )}
          />
          <Pagination
            page={currentPage}
            pageSize={size}
            total={visibleJobs.length}
            onPage={setPage}
            onPageSize={(next) => {
              setSize(next);
              setPage(1);
            }}
          />
        </section>
      )}
      {chartPage && activeIds.length > 0 && (
        <section className="bg-card space-y-4 rounded-xl border p-5">
          <nav
            aria-label="현재 차트 위치"
            className="flex flex-wrap items-center gap-2 border-b pb-3 text-sm"
          >
            <button className="text-muted-foreground hover:underline" onClick={backToList}>
              작업 목록
            </button>
            <span aria-hidden="true">/</span>
            {single && comparisonIds.length > 1 && (
              <>
                <button
                  className="text-muted-foreground hover:underline"
                  onClick={() => {
                    setFileSearch("");
                    navigate({ job: null, view: null, file: null });
                  }}
                >
                  {comparisonIds.length}개 작업 비교
                </button>
                <span aria-hidden="true">/</span>
              </>
            )}
            <button
              className={stageView ? "font-semibold" : "text-muted-foreground hover:underline"}
              aria-current={stageView ? "page" : undefined}
              onClick={() => navigate({ view: null, file: null, step: null })}
            >
              {single
                ? `작업 #${activeIds[0]} · ${jobs.find((job) => job.job_id === activeIds[0])?.title ?? ""}`
                : `${activeIds.length}개 작업 비교`}
            </button>
            {!stageView && (
              <>
                <span aria-hidden="true">/</span>
                <button
                  className={activeFile ? "text-muted-foreground hover:underline" : "font-semibold"}
                  aria-current={!activeFile ? "page" : undefined}
                  onClick={() => navigate({ file: null, step: null })}
                >
                  {stageLabel(stage)}
                </button>
                {activeStep && (
                  <>
                    <span aria-hidden="true">/</span>
                    <span className="font-semibold" aria-current={!activeFile ? "page" : undefined}>
                      {activeStep}
                    </span>
                  </>
                )}
                {activeFile && (
                  <>
                    <span aria-hidden="true">/</span>
                    <span
                      className="max-w-80 truncate font-semibold"
                      title={activeFile}
                      aria-current="page"
                    >
                      {activeFile}
                    </span>
                  </>
                )}
              </>
            )}
          </nav>
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="font-semibold">
              {single ? `작업 #${activeIds[0]}` : `${activeIds.length}개 작업`} ·{" "}
              {stageView ? "Stage 처리시간" : `${stageLabel(stage)} Step 처리시간`}
            </h2>
            <ButtonGroup aria-label="차트 범위">
              <Button
                size="sm"
                variant={stageView ? "default" : "outline"}
                onClick={() => navigate({ view: null, file: null, step: null })}
              >
                전체 단계
              </Button>
              <Button
                size="sm"
                variant={!stageView ? "default" : "outline"}
                onClick={() => navigate({ view: "step" })}
              >
                Step 상세
              </Button>
            </ButtonGroup>
            {!stageView && (
              <>
                <select
                  aria-label="Stage"
                  className="border-input bg-background h-9 rounded-md border px-2 text-sm"
                  value={stage}
                  onChange={(e) => navigate({ stage: e.target.value, step: null })}
                >
                  {["ingest", "extract", "semantic", "relation"].map((key) => (
                    <option key={key} value={key}>
                      {stageLabel(key)}
                    </option>
                  ))}
                </select>
                {!jobLevelStage && (
                  <>
                    <ButtonGroup aria-label="Step 기록 단위">
                      <Button
                        size="sm"
                        variant={unit === "file" ? "default" : "outline"}
                        onClick={() => navigate({ unit: "file" })}
                      >
                        문서
                      </Button>
                      {stage === "semantic" && (
                        <Button
                          size="sm"
                          variant={unit === "chunk" ? "default" : "outline"}
                          onClick={() => navigate({ unit: "chunk" })}
                        >
                          Chunk
                        </Button>
                      )}
                    </ButtonGroup>
                    {unit === "chunk" && !activeStep && (
                      <ButtonGroup aria-label="Chunk 차트 유형">
                        <Button
                          size="sm"
                          variant={!boxPlot ? "default" : "outline"}
                          onClick={() => navigate({ chart: null })}
                        >
                          선
                        </Button>
                        <Button
                          size="sm"
                          variant={boxPlot ? "default" : "outline"}
                          onClick={() => navigate({ chart: "box" })}
                        >
                          박스플롯
                        </Button>
                      </ButtonGroup>
                    )}
                    <select
                      aria-label="문서 선택"
                      className="border-input bg-background h-9 max-w-72 rounded-md border px-2 text-sm"
                      value={activeFile ?? ""}
                      onChange={(e) => navigate({ file: e.target.value || null })}
                    >
                      <option value="">전체 문서</option>
                      {docs
                        .filter(([name]) =>
                          name.toLocaleLowerCase().includes(fileSearch.toLocaleLowerCase()),
                        )
                        .map(([name, count]) => (
                          <option key={name} value={name}>
                            {count > 1 ? `${name} · ${count}건` : name}
                          </option>
                        ))}
                    </select>
                    <Input
                      className="w-56"
                      aria-label="문서 검색"
                      placeholder="문서명 또는 ID 검색"
                      value={fileSearch}
                      onChange={(e) => setFileSearch(e.target.value)}
                    />
                  </>
                )}
              </>
            )}
          </div>
          {timingQuery.error && (
            <p role="alert" className="text-destructive text-sm">
              {timingQuery.error.message}
            </p>
          )}
          {/* 조회 중에는 차트 · 표 위에 overlay. 첫 조회는 자리를 잡아 overlay 높이 확보. */}
          <div
            className={cn("relative", !timing && timingQuery.isFetching && "min-h-[460px]")}
            aria-busy={timingQuery.isFetching}
          >
            {timingQuery.isFetching && (
              <div
                role="status"
                className="bg-background/70 absolute inset-0 z-10 flex items-center justify-center rounded-lg backdrop-blur-[1px]"
              >
                <span className="bg-card text-muted-foreground flex items-center gap-2 rounded-full border px-4 py-2 text-sm shadow-sm">
                  <Loader2 aria-hidden="true" className="text-primary size-4 animate-spin" />
                  처리 기록을 불러오는 중
                </span>
              </div>
            )}
            {timing && (
              <>
                {stageView || displayedPoints.length > 0 ? (
                  <ComparisonChart
                    jobs={timing.jobs}
                    points={stageView ? allPoints : points}
                    unit={unit}
                    fileId={activeFile}
                    stageView={stageView}
                    onJob={(id, stageId) => {
                      setFileSearch("");
                      navigate({
                        job: String(id),
                        view: "step",
                        stage: stageId,
                        unit: null,
                        file: null,
                      });
                    }}
                    onStage={(stageId) => {
                      setFileSearch("");
                      navigate({
                        view: "step",
                        stage: stageId,
                        unit: null,
                        file: null,
                        step: null,
                      });
                    }}
                    step={activeStep}
                    boxPlot={boxPlot}
                    onStep={(name) => navigate({ step: name })}
                    onFile={(id) => navigate({ file: id })}
                  />
                ) : (
                  <p className="text-muted-foreground py-12 text-center">
                    선택한 범위의 Step 기록이 없습니다.
                  </p>
                )}
              </>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
