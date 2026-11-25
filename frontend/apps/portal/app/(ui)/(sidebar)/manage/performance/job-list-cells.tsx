"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, ChevronDown, CircleAlert, FileText, Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import { Button } from "@/components/ui/button";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { JobOutputStage, JobState } from "@/lib/api/jobs";
import type { TimingJob } from "@/lib/api/performance";
import { formatWhen } from "@/lib/format";
import { jobOutputsQueryOptions } from "@/lib/queries/jobs";

import { STATE_VIEW, type JobTone } from "../../jobs/_components/job-ui";
import { duration, stageLabel } from "./timing-stats";

/** 목록에 요약하는 작업 옵션. 켜진 것만 표시. */
export const JOB_OPTIONS: Readonly<Record<string, string>> = {
  enrichment: "의미 보강",
  domain_expert: "도메인 지식",
  governance: "거버넌스",
};

const DOCUMENT_PAGE_SIZE = 10;

/** 문서 한 건의 단계 run 상태 표기. `COMPLETED` 는 따로 판정. */
const RUN_STATE: Readonly<Record<string, { label: string; tone: JobTone }>> = {
  FAILED: { label: "실패", tone: "error" },
  ABORTED: { label: "중단", tone: "error" },
  RUNNING: { label: "처리 중", tone: "running" },
  STANDBY: { label: "검토 대기", tone: "review" },
  REQUESTED: { label: "요청", tone: "waiting" },
  REGISTERED: { label: "등록", tone: "waiting" },
};

export function jobStateView(status: string): { label: string; tone: JobTone } {
  return STATE_VIEW[status as JobState] ?? { label: status, tone: "waiting" };
}

/** 작업 처리시간 표기. STANDBY 의 미확정 시간은 `미실행`. */
export function jobDuration(job: TimingJob): string {
  if (job.processing_ms != null) return duration(job.processing_ms);
  return job.status === "STANDBY" ? "미실행" : "기록없음";
}

/**
 * 문서 한 건의 최종 상태.
 *
 * @remarks
 * 끝나지 않았거나 실패한 첫 단계가 있으면 그 단계로 표기. 전부 완료면 작업이 `DONE` 일 때만
 * `완료`, 아니면 마지막으로 도달한 단계까지 완료로 표기. 도달하지 않은 단계는 상태가 `null`.
 */
function documentState(stages: JobOutputStage[], jobStatus: string) {
  const open = stages.find((stage) => stage.status && stage.status !== "COMPLETED");
  if (open?.status) {
    const state = RUN_STATE[open.status] ?? { label: open.status, tone: "waiting" as const };
    return { ...state, label: `${stageLabel(open.id)} ${state.label}` };
  }
  const reached = stages.filter((stage) => stage.status === "COMPLETED").at(-1);
  if (jobStatus === "DONE" || !reached) return { label: "완료", tone: "success" as const };
  return { label: `${stageLabel(reached.id)}까지 완료`, tone: "success" as const };
}

function parameterText(value: unknown): string {
  return typeof value === "object" && value !== null ? JSON.stringify(value) : String(value);
}

/** 작업 이름에 hover 하면 뜨는 작업 상세. 시각 · 처리 수치 · 작업 옵션 전체. */
export function JobDetailCard({ job, children }: { job: TimingJob; children: ReactNode }) {
  const state = jobStateView(job.status);
  const parameters = job.parameters ?? {};
  const extra = Object.entries(parameters).filter(([key]) => !(key in JOB_OPTIONS));
  return (
    <HoverCard openDelay={300} closeDelay={100}>
      <HoverCardTrigger asChild>{children}</HoverCardTrigger>
      <HoverCardContent className="w-80 space-y-3 text-sm">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="text-muted-foreground text-xs tabular-nums">#{job.job_id}</span>
            <StatusBadge tone={state.tone}>{state.label}</StatusBadge>
          </div>
          <p className="break-words font-semibold leading-snug">{job.title}</p>
        </div>
        <dl className="bg-muted/40 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 rounded-md p-3 text-xs">
          <dt className="text-muted-foreground">시작 시각</dt>
          <dd className="tabular-nums">{formatWhen(job.started_at)}</dd>
          <dt className="text-muted-foreground">마지막 처리</dt>
          <dd className="tabular-nums">{formatWhen(job.completed_at)}</dd>
          <dt className="text-muted-foreground">처리시간</dt>
          <dd className="font-medium tabular-nums">{jobDuration(job)}</dd>
          <dt className="text-muted-foreground">문서</dt>
          <dd className="tabular-nums">
            {job.file_count.toLocaleString()}개
            {job.failed_file_count > 0 && (
              <span className="text-destructive"> · 실패 {job.failed_file_count}</span>
            )}
          </dd>
          <dt className="text-muted-foreground">Chunk</dt>
          <dd className="tabular-nums">{job.chunk_count?.toLocaleString() ?? "기록없음"}</dd>
        </dl>
        <div className="space-y-1.5">
          <p className="text-muted-foreground text-xs font-medium">작업 옵션</p>
          <ul className="flex flex-wrap gap-1.5">
            {Object.entries(JOB_OPTIONS).map(([key, label]) => {
              const on = parameters[key] === true;
              return (
                <li
                  key={key}
                  className={
                    on
                      ? "border-primary/30 bg-primary/10 text-primary rounded-full border px-2 py-0.5 text-xs font-medium"
                      : "text-muted-foreground rounded-full border border-dashed px-2 py-0.5 text-xs line-through"
                  }
                >
                  {label}
                </li>
              );
            })}
          </ul>
          {extra.length > 0 && (
            <dl className="grid max-h-28 grid-cols-[auto_1fr] gap-x-3 gap-y-1 overflow-y-auto pt-1 font-mono text-[11px]">
              {extra.map(([key, value]) => (
                <div key={key} className="contents">
                  <dt className="text-muted-foreground">{key}</dt>
                  <dd className="truncate" title={parameterText(value)}>
                    {parameterText(value)}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </HoverCardContent>
    </HoverCard>
  );
}

/** 문서 수 셀. 누르면 그 작업이 처리한 문서 목록과 문서별 최종 상태를 표시. */
export function JobDocuments({ job }: { job: TimingJob }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const [settled, setSettled] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettled(search.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);
  const query = useQuery({
    ...jobOutputsQueryOptions(job.job_id, { q: settled, page, size: DOCUMENT_PAGE_SIZE }),
    enabled: open,
  });
  const items = query.data?.items ?? [];
  const total = query.data?.total ?? 0;
  const pages = query.data?.total_pages ?? 1;

  if (!job.file_count) return <span className="text-muted-foreground">기록없음</span>;
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          className="-ml-2 h-auto gap-1.5 px-2 py-1 font-medium tabular-nums"
          aria-label={`작업 ${job.job_id} 처리 문서 ${job.file_count}개 보기`}
        >
          <FileText aria-hidden="true" className="text-muted-foreground size-4" />
          {job.file_count.toLocaleString()}개
          {job.failed_file_count > 0 && (
            <span className="text-destructive">· 실패 {job.failed_file_count}</span>
          )}
          <ChevronDown aria-hidden="true" className="text-muted-foreground size-3.5" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[26rem] max-w-[calc(100vw-2rem)] p-0">
        <div className="flex items-start justify-between gap-3 border-b px-4 py-3">
          <div className="min-w-0">
            <p className="text-sm font-semibold">처리 문서</p>
            <p className="text-muted-foreground truncate text-xs">
              #{job.job_id} · {job.title}
            </p>
          </div>
          <Button asChild variant="ghost" size="sm" className="shrink-0">
            <Link href={`/jobs/${job.job_id}`}>
              작업 상세
              <ArrowUpRight aria-hidden="true" className="size-3.5" />
            </Link>
          </Button>
        </div>
        <div className="space-y-2 p-3">
          <Input
            className="h-8 text-xs"
            aria-label="문서 이름 검색"
            placeholder="문서 이름 검색"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          {query.isError ? (
            <p role="alert" className="text-destructive px-1 py-6 text-center text-xs">
              {query.error.message}
            </p>
          ) : query.isPending ? (
            <p
              role="status"
              className="text-muted-foreground flex items-center justify-center gap-2 py-6 text-xs"
            >
              <Loader2 aria-hidden="true" className="size-3.5 animate-spin" />
              문서 목록을 불러오는 중
            </p>
          ) : !items.length ? (
            <p className="text-muted-foreground py-6 text-center text-xs">
              {settled ? "검색 결과 없음" : "문서 기록이 없습니다."}
            </p>
          ) : (
            <ul className="max-h-80 divide-y overflow-y-auto" aria-label="처리 문서 목록">
              {items.map((item) => {
                const state = documentState(item.stages, job.status);
                return (
                  <li key={item.run_id} className="flex items-center gap-2.5 px-1 py-2">
                    {state.tone === "error" ? (
                      <CircleAlert
                        aria-hidden="true"
                        className="text-destructive size-4 shrink-0"
                      />
                    ) : (
                      <FileText
                        aria-hidden="true"
                        className="text-muted-foreground size-4 shrink-0"
                      />
                    )}
                    <div className="min-w-0 flex-1 text-sm">
                      <TruncatedFilename name={item.input_name} />
                      {item.connection_nm && (
                        <p className="text-muted-foreground truncate text-[11px]">
                          {item.connection_nm}
                        </p>
                      )}
                    </div>
                    <StatusBadge tone={state.tone} className="shrink-0">
                      {state.label}
                    </StatusBadge>
                  </li>
                );
              })}
            </ul>
          )}
          {pages > 1 && (
            <div className="flex items-center justify-between border-t pt-2 text-xs">
              <span className="text-muted-foreground tabular-nums">
                {(page - 1) * DOCUMENT_PAGE_SIZE + 1}–{Math.min(page * DOCUMENT_PAGE_SIZE, total)} /{" "}
                {total.toLocaleString()}
              </span>
              <div className="flex gap-1">
                <Button
                  size="sm"
                  variant="outline"
                  className="h-7"
                  disabled={page <= 1 || query.isFetching}
                  onClick={() => setPage(page - 1)}
                >
                  이전
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  className="h-7"
                  disabled={page >= pages || query.isFetching}
                  onClick={() => setPage(page + 1)}
                >
                  다음
                </Button>
              </div>
            </div>
          )}
        </div>
      </PopoverContent>
    </Popover>
  );
}
