"use client";

import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";

import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useAlert } from "@/hooks/use-confirm";
import type { JobRow } from "@/lib/api/jobs";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { jobsQueryOptions, useDraftJob } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import {
  ALL,
  EMPTY_COUNTS,
  isFiltered,
  STATE_OPTIONS,
  toggleState,
  toQuery,
  type JobFilterState,
} from "../_lib/job-filter";
import { MENU_LABEL, type JobAction, type JobMenuItem } from "../_lib/job-view";
import { JobCard } from "./job-card";

/** 검색어 입력이 멈춘 뒤 질의를 보내기까지의 대기 시간. */
const TYPING_PAUSE_MS = 500;

export function JobList() {
  const alert = useAlert();
  const toDraft = useDraftJob();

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

  // 목록은 항상 summary 다. 상세는 펼친 카드가 자기 것만 따로 조회한다.
  const queryFilter = toQuery({ ...filter, keyword: settled });
  const { data, isError, isPending, refetch } = useQuery(jobsQueryOptions(queryFilter));
  const rows = data?.items ?? [];
  const counts = data?.counts ?? EMPTY_COUNTS;

  /** 필터 변경 시 1페이지로 복귀. 3페이지에서 조건을 좁히면 빈 페이지 노출. */
  function narrow(patch: Partial<JobFilterState>) {
    setFilter((current) => ({ ...current, ...patch, page: 1 }));
  }

  async function runMenu(job: JobRow, item: JobMenuItem) {
    if (item !== "draft") {
      await notReady(job, MENU_LABEL[item]);
      return;
    }
    try {
      await toDraft.mutateAsync(job.job_id);
    } catch (cause) {
      await alert({
        title: "작성 중으로 되돌리지 못했습니다.",
        description: cause instanceof Error ? cause.message : String(cause),
      });
    }
  }

  async function notReady(job: JobRow, what: string) {
    await alert({
      title: "준비 중입니다.",
      description: `${job.title} — ${what} 은(는) 아직 연결되지 않은 동작입니다.`,
    });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="relative w-80">
          <Search className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2" />
          <Input
            value={filter.keyword}
            onChange={(event) => narrow({ keyword: event.target.value })}
            placeholder="Job 이름 검색"
            aria-label="Job 검색"
            className="pl-9"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap gap-2" role="group" aria-label="상태 필터">
            {/* 전체는 토글이 아니라 선택 해제. 눌린 상태는 선택이 비었을 때 */}
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-pressed={filter.states.length === 0}
              className={cn("gap-1.5", filter.states.length === 0 && "border-primary bg-secondary")}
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
          </div>
        </div>
      </div>

      {!data && isPending ? (
        <div className="space-y-4">
          {Array.from({ length: 2 }, (_, index) => (
            <Skeleton key={index} className="h-32 w-full rounded-xl" />
          ))}
        </div>
      ) : !data && isError ? (
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-3 py-8">
            <p className="text-status-error text-sm">Job 목록을 불러오지 못했습니다.</p>
            <Button type="button" variant="outline" onClick={() => void refetch()}>
              다시 시도
            </Button>
          </CardContent>
        </Card>
      ) : rows.length === 0 ? (
        <Card>
          <CardContent className="text-muted-foreground py-14 text-center text-sm">
            {isFiltered(filter) ? "조건에 맞는 Job 이 없습니다." : "등록된 Job 이 없습니다."}
          </CardContent>
        </Card>
      ) : (
        <ol className="space-y-4">
          {rows.map((job) => (
            <li key={job.job_id}>
              <JobCard
                job={job}
                onMenu={(item) => void runMenu(job, item)}
                onAction={(action: JobAction) => void notReady(job, ACTION_LABEL[action])}
              />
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
    </div>
  );
}

/** 미구현 조치의 표시 이름. 준비 중 안내 문구에 사용. */
const ACTION_LABEL: Record<JobAction, string> = {
  "error-detail": "오류 상세",
  "stop-scan": "스캔 중단",
  "scan-detail": "스캔 상세 보기",
  "failed-files": "실패 내역",
  review: "후보 검토",
};
