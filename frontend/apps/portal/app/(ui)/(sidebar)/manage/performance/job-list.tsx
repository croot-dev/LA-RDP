"use client";

import { useQuery } from "@tanstack/react-query";
import dayjs from "dayjs";
import { Check } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { PageHeader } from "@/components/ardp/page-header";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import type { TimingJob } from "@/lib/api/performance";
import { formatWhen } from "@/lib/format";
import { timingJobsQueryOptions } from "@/lib/queries/performance";

import { DocumentList } from "./document-list";
import { jobStateView, optionText } from "./job-labels";
import { MAX_COMPARE_JOBS } from "./job-stage-compare";
import { duration } from "./timing-stats";

/** 목록에 나오는 작업 상태. 필터 버튼 순서. */
const STATUSES = ["DONE", "FAILED", "STANDBY", "CANCELED"] as const;

/** 작업 처리시간 표기. STANDBY 의 미확정 시간은 `미실행`. */
function jobDuration(job: TimingJob): string {
  if (job.processing_ms != null) return duration(job.processing_ms);
  return job.status === "STANDBY" ? "미실행" : "기록없음";
}

/**
 * 처리 시간 분석의 작업 목록. 작업을 고르면 그 작업의 타임라인으로 이동.
 *
 * @remarks
 * 기간 · 상태는 URL 에 보관해 타임라인에서 돌아와도 유지.
 */
export function JobList() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date());
  const from = params.get("from") ?? dayjs(today).subtract(6, "day").format("YYYY-MM-DD");
  const to = params.get("to") ?? today;
  // `status=DONE,FAILED`. 없거나 모르는 값만 있으면 전체 상태.
  const statuses = STATUSES.filter((value) =>
    (params.get("status") ?? "").split(",").includes(value),
  );
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(20);
  const [slowFirst, setSlowFirst] = useState(false);
  const selectedIds = (params.get("compare_jobs") ?? "")
    .split(",")
    .map(Number)
    .filter((id) => Number.isSafeInteger(id) && id > 0);
  const navigate = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(patch)) {
      if (value === null) next.delete(key);
      else next.set(key, value);
    }
    setPage(1);
    router.replace(`${pathname}?${next}`, { scroll: false });
  };
  const toggleStatus = (value: (typeof STATUSES)[number]) => {
    const next = statuses.includes(value)
      ? statuses.filter((item) => item !== value)
      : STATUSES.filter((item) => item === value || statuses.includes(item));
    navigate({ status: next.length && next.length < STATUSES.length ? next.join(",") : null });
  };
  const documentView = params.get("view") === "documents";
  const validRange = Boolean(from && to && from <= to);
  const listQuery = useQuery({
    ...timingJobsQueryOptions(from, to),
    enabled: validRange && !documentView,
  });
  const jobs = (listQuery.data?.jobs ?? [])
    .filter((job) => !statuses.length || statuses.some((value) => value === job.status))
    .filter((job) =>
      `${job.job_id} ${job.title}`.toLocaleLowerCase().includes(search.toLocaleLowerCase()),
    )
    .sort((a, b) =>
      slowFirst ? (b.processing_ms ?? -1) - (a.processing_ms ?? -1) : b.job_id - a.job_id,
    );
  const currentPage = Math.min(page, Math.max(1, Math.ceil(jobs.length / size)));
  const pageJobs = jobs.slice((currentPage - 1) * size, currentPage * size);
  const setCompare = (ids: number[]) => {
    const search = new URLSearchParams(params);
    const next = [...new Set(ids)].slice(0, MAX_COMPARE_JOBS);
    if (next.length) search.set("compare_jobs", next.join(","));
    else search.delete("compare_jobs");
    router.replace(`${pathname}?${search}`, { scroll: false });
  };
  const pageSelected = pageJobs.filter((job) => selectedIds.includes(job.job_id)).length;
  const compareHref = (() => {
    const next = new URLSearchParams(params);
    return `/manage/performance/job-compare?${next}`;
  })();
  const jobGraphHref = (jobId: number) => {
    const next = new URLSearchParams(params);
    next.set("compare_jobs", String(jobId));
    next.delete("job");
    return `/manage/performance/job-compare?${next}`;
  };

  return (
    <div className="min-w-0 max-w-full space-y-5">
      <PageHeader
        title="처리 시간 분석"
        description="작업을 누르면 단계별 처리시간 그래프를 봅니다."
        path={[{ label: "Manage" }, { label: "Performance" }]}
      />
      <section className="bg-card space-y-4 rounded-xl border p-5">
        <ButtonGroup aria-label="목록 단위">
          <Button
            size="sm"
            variant={documentView ? "outline" : "default"}
            onClick={() => navigate({ view: null })}
          >
            작업
          </Button>
          <Button
            size="sm"
            variant={documentView ? "default" : "outline"}
            onClick={() => navigate({ view: "documents" })}
          >
            문서 (같은 문서 비교)
          </Button>
        </ButtonGroup>
        <div className="flex flex-wrap items-end gap-3">
          <label className="space-y-1 text-sm">
            시작일
            <Input
              type="date"
              value={from}
              max={to}
              onChange={(e) => navigate({ from: e.target.value })}
            />
          </label>
          <label className="space-y-1 text-sm">
            종료일
            <Input
              type="date"
              value={to}
              min={from}
              onChange={(e) => navigate({ to: e.target.value })}
            />
          </label>
          <ButtonGroup aria-label="작업 상태 (여러 개 선택 가능)">
            <Button
              variant="outline"
              size="sm"
              aria-pressed={!statuses.length}
              className={!statuses.length ? "border-primary bg-secondary" : undefined}
              onClick={() => navigate({ status: null })}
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
          <Input
            className="w-full sm:ml-auto sm:w-64"
            placeholder={documentView ? "문서 이름 또는 작업 검색" : "작업 ID 또는 이름 검색"}
            aria-label="검색"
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
        {documentView ? (
          <DocumentList
            from={from}
            to={to}
            enabled={validRange}
            statuses={statuses}
            search={search}
          />
        ) : (
          <>
            {listQuery.error && (
              <p role="alert" className="text-destructive text-sm">
                {listQuery.error.message}
              </p>
            )}
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span>
                작업 선택: {selectedIds.length}개 (최대 {MAX_COMPARE_JOBS}개)
              </span>
              {selectedIds.length > 0 && (
                <Button size="sm" variant="ghost" onClick={() => setCompare([])}>
                  선택 해제
                </Button>
              )}
              <Button
                asChild={selectedIds.length >= 1}
                className="ml-auto"
                disabled={selectedIds.length < 1}
              >
                {selectedIds.length >= 1 ? (
                  <Link href={compareHref}>선택 작업 비교</Link>
                ) : (
                  <span>선택 작업 비교</span>
                )}
              </Button>
            </div>
            <DataTable
              rows={pageJobs}
              rowKey={(job) => job.job_id}
              columnCount={7}
              isPending={listQuery.isPending}
              empty="조건에 맞는 작업이 없습니다."
              head={
                <>
                  <TableHead className="w-10">
                    <Checkbox
                      aria-label="이 페이지 작업 전체 선택 · 해제"
                      disabled={!pageJobs.length}
                      checked={
                        pageJobs.length > 0 && pageSelected === pageJobs.length
                          ? true
                          : pageSelected
                            ? "indeterminate"
                            : false
                      }
                      onCheckedChange={(checked) => {
                        const ids = pageJobs.map((job) => job.job_id);
                        setCompare(
                          checked === true
                            ? [...selectedIds, ...ids]
                            : selectedIds.filter((id) => !ids.includes(id)),
                        );
                      }}
                    />
                  </TableHead>
                  <TableHead>작업</TableHead>
                  <TableHead>상태</TableHead>
                  <TableHead>문서</TableHead>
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
                      aria-label={`작업 ${job.job_id} 단계 비교`}
                      checked={selectedIds.includes(job.job_id)}
                      disabled={
                        selectedIds.length >= MAX_COMPARE_JOBS && !selectedIds.includes(job.job_id)
                      }
                      onCheckedChange={(checked) =>
                        setCompare(
                          checked === true
                            ? [...selectedIds, job.job_id]
                            : selectedIds.filter((id) => id !== job.job_id),
                        )
                      }
                    />
                  </TableCell>
                  <TableCell className="max-w-72">
                    <Link
                      href={jobGraphHref(job.job_id)}
                      className="block truncate font-medium hover:underline"
                    >
                      {job.title}
                    </Link>
                    <span className="text-muted-foreground text-xs">#{job.job_id}</span>
                  </TableCell>
                  <TableCell>
                    <StatusBadge tone={jobStateView(job.status).tone}>
                      {jobStateView(job.status).label}
                    </StatusBadge>
                  </TableCell>
                  <TableCell className="whitespace-nowrap tabular-nums">
                    {job.file_count.toLocaleString()}개
                    {job.failed_file_count > 0 && (
                      <span className="text-destructive"> · 실패 {job.failed_file_count}</span>
                    )}
                  </TableCell>
                  <TableCell className="max-w-56">
                    <span className="block truncate">{optionText(job.parameters)}</span>
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-xs">
                    {formatWhen(job.started_at)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap tabular-nums">
                    {jobDuration(job)}
                  </TableCell>
                </>
              )}
            />
            <Pagination
              page={currentPage}
              pageSize={size}
              total={jobs.length}
              onPage={setPage}
              onPageSize={(next) => {
                setSize(next);
                setPage(1);
              }}
            />
          </>
        )}
      </section>
    </div>
  );
}
