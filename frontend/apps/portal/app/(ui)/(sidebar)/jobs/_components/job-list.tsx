"use client";

import { useQuery } from "@tanstack/react-query";
import { LayoutList, List, Search } from "lucide-react";
import { useEffect, useState } from "react";

import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useAlert } from "@/hooks/use-confirm";
import type { JobRow } from "@/lib/api/jobs";
import { shouldPollJob } from "@/lib/job-policy";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { jobsQueryOptions } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import { JobCard } from "./job-card";
import { JobErrorsDialog } from "./job-errors-dialog";
import {
  ALL,
  EMPTY_COUNTS,
  isFiltered,
  STATE_OPTIONS,
  toggleState,
  toQuery,
  type JobFilterState,
} from "./job-filter";
import { JobListRow } from "./job-list-row";
import type { JobAction } from "./job-ui";

/** 검색어 입력이 멈춘 뒤 질의를 보내기까지의 대기 시간. */
const TYPING_PAUSE_MS = 500;

/** 목록의 표시 방식. 같은 질의 결과를 어느 컴포넌트로 그릴지 결정. */
type JobViewMode = "list" | "expanded";

/**
 * Job 목록 화면. 검색·상태 필터·페이지와 두 보기의 전환을 담당.
 *
 * @remarks
 * 질의는 여기 한 곳에서만 보낸다. 보기 전환은 같은 결과를 {@link JobListRow} 와
 * {@link JobCard} 중 어느 쪽으로 그릴지의 문제라 재조회가 불필요.
 *
 * 목록형 테이블의 열 구성은 {@link JobListRow} 의 셀과 짝이다.
 */
export function JobList() {
  const alert = useAlert();
  const [errorJob, setErrorJob] = useState<JobRow | null>(null);
  const [viewMode, setViewMode] = useState<JobViewMode>("list");

  const [filter, setFilter] = useState<JobFilterState>({
    keyword: "",
    states: [],
    page: 1,
    pageSize: DEFAULT_PAGE_SIZE,
  });
  /** 질의에 실리는 검색어. 입력 정지 후 반영. */
  const [settled, setSettled] = useState(filter.keyword);

  useEffect(() => {
    const timer = setTimeout(() => setSettled(filter.keyword), TYPING_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [filter.keyword]);

  // 목록 summary와 기존 상세 캐시는 보기 형식과 무관하게 공유한다.
  const queryFilter = toQuery({ ...filter, keyword: settled });
  const { data, isError, isPending, refetch } = useQuery(jobsQueryOptions(queryFilter));
  const rows = data?.items ?? [];
  const counts = data?.counts ?? EMPTY_COUNTS;

  /** 필터 변경 시 1페이지로 복귀. 3페이지에서 조건을 좁히면 빈 페이지 노출. */
  function narrow(patch: Partial<JobFilterState>) {
    setFilter((current) => ({ ...current, ...patch, page: 1 }));
  }

  function handleAction(job: JobRow, action: JobAction) {
    if (action === "error-detail" || action === "failed-files") {
      setErrorJob(job);
      return;
    }
    void notReady(job, ACTION_LABEL[action]);
  }

  async function notReady(job: JobRow, what: string) {
    await alert({
      title: "준비 중입니다.",
      description: `${job.title} — ${what} 은(는) 아직 연결되지 않은 동작입니다.`,
    });
  }

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <ButtonGroup aria-label="상태 필터">
              {/* 전체는 토글이 아니라 선택 해제. 눌린 상태는 선택이 비었을 때 */}
              <Button
                type="button"
                variant="outline"
                size="sm"
                aria-pressed={filter.states.length === 0}
                className={cn(
                  "gap-1.5",
                  filter.states.length === 0 && "border-primary bg-secondary",
                )}
                onClick={() => narrow({ states: [] })}
              >
                <span className={ALL.tone}>{ALL.label}</span>
                <span className="tabular-nums">{ALL.count(counts)}</span>
              </Button>

              {STATE_OPTIONS.map((option) => {
                const selected = filter.states.includes(option.key);
                return (
                  <Button
                    key={option.key}
                    type="button"
                    variant="outline"
                    size="sm"
                    aria-pressed={selected}
                    className={cn("gap-1.5", selected && "border-primary bg-secondary")}
                    onClick={() => narrow({ states: toggleState(filter.states, option.key) })}
                  >
                    <span className={option.tone}>{option.label}</span>
                    <span className="tabular-nums">{option.count(counts)}</span>
                  </Button>
                );
              })}
            </ButtonGroup>
          </div>
          <div className="relative w-full sm:w-72">
            <Search className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2" />
            <Input
              value={filter.keyword}
              onChange={(event) => narrow({ keyword: event.target.value })}
              placeholder="작업 이름 검색"
              aria-label="작업 검색"
              className="pl-9"
            />
          </div>

          <ButtonGroup aria-label="작업 보기 방식" className="ml-auto">
            <Button
              type="button"
              size="sm"
              variant="outline"
              aria-pressed={viewMode === "list"}
              className={cn(
                "gap-1.5 px-2.5 text-xs",
                viewMode === "list" && "border-primary bg-secondary text-primary",
              )}
              onClick={() => setViewMode("list")}
            >
              <List className="size-3.5" />
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              aria-pressed={viewMode === "expanded"}
              className={cn(
                "gap-1.5 px-2.5 text-xs",
                viewMode === "expanded" && "border-primary bg-secondary text-primary",
              )}
              onClick={() => setViewMode("expanded")}
            >
              <LayoutList className="size-3.5" />
            </Button>
          </ButtonGroup>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {!data && isPending ? (
          <div className="space-y-4">
            {Array.from({ length: 2 }, (_, index) => (
              <Skeleton key={index} className="h-32 w-full rounded-xl" />
            ))}
          </div>
        ) : !data && isError ? (
          <div role="alert" className="flex flex-wrap items-center justify-between gap-3 py-8">
            <p className="text-status-error text-sm">Job 목록을 불러오지 못했습니다.</p>
            <Button type="button" variant="outline" onClick={() => void refetch()}>
              다시 시도
            </Button>
          </div>
        ) : rows.length === 0 ? (
          <div className="text-muted-foreground py-14 text-center text-sm">
            {isFiltered(filter) ? "조건에 맞는 Job 이 없습니다." : "등록된 Job 이 없습니다."}
          </div>
        ) : viewMode === "list" ? (
          <div className="bg-card overflow-hidden rounded-xl border">
            <Table>
              <TableHeader>
                <TableRow className="bg-muted/40">
                  <TableHead className="pl-2">이름</TableHead>
                  <TableHead className="text-center">상태</TableHead>
                  <TableHead className="text-center">진행률</TableHead>
                  <TableHead className="text-center">단계</TableHead>
                  <TableHead>마지막 업데이트</TableHead>
                  <TableHead className="pr-2 text-right">실행</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((job) => (
                  <JobListRow
                    key={job.job_id}
                    job={job}
                    onAction={(action) => handleAction(job, action)}
                  />
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          <ol className="space-y-3">
            {rows.map((job) => (
              <li key={job.job_id}>
                <JobCard job={job} onAction={(action: JobAction) => handleAction(job, action)} />
              </li>
            ))}
          </ol>
        )}

        {!data ? null : (
          <Pagination
            page={filter.page}
            pageSize={filter.pageSize}
            total={data.total}
            onPage={(page) => setFilter((current) => ({ ...current, page }))}
            onPageSize={(pageSize) => narrow({ pageSize })}
            unit="건"
          />
        )}
      </CardContent>
      {errorJob ? (
        <JobErrorsDialog
          jobId={errorJob.job_id}
          jobTitle={errorJob.title}
          open
          onOpenChange={(open) => {
            if (!open) setErrorJob(null);
          }}
          live={rows.some((job) => job.job_id === errorJob.job_id && shouldPollJob(job))}
        />
      ) : null}
    </Card>
  );
}

/** 미구현 조치의 표시 이름. 준비 중 안내 문구에 사용. */
const ACTION_LABEL: Record<JobAction, string> = {
  "error-detail": "오류 상세",
  "stop-scan": "스캔 중단",
  "scan-detail": "스캔 상세 보기",
  "failed-files": "실패 내역",
};
