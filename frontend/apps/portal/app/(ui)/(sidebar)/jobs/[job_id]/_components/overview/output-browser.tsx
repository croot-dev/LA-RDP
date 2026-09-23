"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { detailGrid, DetailRow } from "@/components/ardp/connection-detail";
import { CopyablePath } from "@/components/ardp/copyable-path";
import { DataTable } from "@/components/ardp/data-table";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Pagination } from "@/components/ardp/pagination";
import { StatusBadge } from "@/components/ardp/status-badge";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import type { JobPipelineStage, JobState } from "@/lib/api/jobs";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { stageOutputsQueryOptions, JOB_DETAILS_POLL_MS } from "@/lib/queries/jobs";

import { STAGE_LABEL } from "../../../_components/job-ui";
import { panel } from "./panel";
import { statusLabel, statusTone } from "./pipeline-data";

/** {@link OutputBrowser} 의 props. */
export interface OutputBrowserProps {
  jobId: number;
  stages: JobPipelineStage[];
  scenario: JobState;
}

/** 단계 하나가 만들어 낸 산출물 목록. */
export function OutputBrowser({ jobId, stages, scenario }: OutputBrowserProps) {
  const [outputStep, setOutputStep] = useState("ingest");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  // source_name/status_msg는 아직 계약에 없는 확장 필드다.
  const [detail, setDetail] = useState<any>(null);
  const [settledSearch, setSettledSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettledSearch(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);
  const query = useQuery({
    ...stageOutputsQueryOptions(jobId, outputStep, {
      q: settledSearch,
      status: status === "all" ? "" : status,
      page,
      size: pageSize,
    }),
    placeholderData: undefined,
    refetchInterval: scenario === "RUNNING" ? JOB_DETAILS_POLL_MS : false,
  });
  const output = stages.find((item) => item.id === outputStep);
  const outputs = query.data?.items ?? [];
  const inactive = scenario === "FAILED" || scenario === "CANCELED";
  return (
    <>
      <section className={panel} aria-label="단계 별 산출물">
        {/* 건수는 Pagination 이 좌측에 낸다 — 제목 옆에 또 두면 두 곳이 갈린다. */}
        <h2 className="mb-3 text-sm font-semibold">단계 별 산출물</h2>
        <div className="mb-3 flex flex-wrap gap-2">
          <select
            aria-label="산출물 단계 필터"
            className="bg-background h-8 rounded-md border px-2 text-xs"
            value={outputStep}
            onChange={(event) => {
              setOutputStep(event.target.value);
              setStatus("all");
              setPage(1);
            }}
          >
            {(stages.length ? stages : Object.keys(STAGE_LABEL).map((id) => ({ id }))).map(
              (stage) => (
                <option key={stage.id} value={stage.id}>
                  {STAGE_LABEL[stage.id]}
                </option>
              ),
            )}
          </select>
          <select
            aria-label="산출물 상태 필터"
            className="bg-background h-8 rounded-md border px-2 text-xs"
            value={status}
            onChange={(event) => {
              setStatus(event.target.value);
              setPage(1);
            }}
          >
            <option value="all">모든 상태</option>
            <option value="COMPLETED">완료</option>
            <option value="FAILED">실패</option>
          </select>
          <Input
            className="h-8 min-w-40 flex-1 text-xs"
            aria-label="산출물 이름 검색"
            placeholder="산출물 이름 검색"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              setPage(1);
            }}
          />
        </div>
        {query.isError && (
          <ErrorRetry
            variant="inline"
            className="mb-3"
            message={query.error.message}
            onRetry={() => void query.refetch()}
          />
        )}
        <DataTable<any>
          rows={query.isError ? [] : outputs}
          isPending={query.isPending}
          rowKey={(item) => `${item.run_id}:${item.attempt_seq}`}
          columnCount={5}
          className="[&_table]:min-w-[760px] [&_table]:table-fixed [&_table]:text-xs"
          empty={
            query.isError
              ? "조회 실패"
              : output?.counts.total === null
                ? inactive
                  ? "미수행 · 산출물 없음"
                  : "실행 대기 · 산출물 없음"
                : "검색 결과 없음"
          }
          head={
            <>
              <TableHead scope="col" className="w-[30%]">
                산출물 이름
              </TableHead>
              <TableHead scope="col" className="w-[18%]">
                Source 이름
              </TableHead>
              <TableHead scope="col">저장 경로</TableHead>
              <TableHead scope="col" className="w-24">
                상태
              </TableHead>
              <TableHead scope="col" className="w-14">
                상세
              </TableHead>
            </>
          }
          renderRow={(item) => (
            <>
              <TableCell className="font-medium">
                <TruncatedFilename name={item.name ?? "—"} />
              </TableCell>
              <TableCell className="text-muted-foreground">
                <span className="block truncate" title={item.source_name}>
                  {item.source_name ?? "—"}
                </span>
              </TableCell>
              <TableCell>
                <CopyablePath value={item.output_uri} />
              </TableCell>
              <TableCell>
                <StatusBadge tone={statusTone(item.status)}>{statusLabel(item.status)}</StatusBadge>
              </TableCell>
              <TableCell>
                <button
                  className="text-primary rounded hover:underline focus-visible:outline-2"
                  type="button"
                  aria-label={`${item.name} 상세 보기`}
                  onClick={() => setDetail(item)}
                >
                  보기
                </button>
              </TableCell>
            </>
          )}
        />
        <Pagination
          disabled={query.isFetching || query.isError}
          page={page}
          pageSize={pageSize}
          total={query.data?.total ?? 0}
          unit="건"
          onPage={setPage}
          onPageSize={(size) => {
            setPageSize(size);
            setPage(1);
          }}
          className="mt-3"
        />
      </section>
      <Dialog
        open={detail !== null}
        onOpenChange={(open) => {
          if (!open) setDetail(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{detail?.name}</DialogTitle>
            <DialogDescription>{STAGE_LABEL[outputStep]}</DialogDescription>
          </DialogHeader>
          <p className="text-sm">
            {detail ? statusLabel(detail.status) : ""}
            {detail?.status_msg ? ` · ${detail.status_msg}` : ""}
          </p>
          {detail?.output_uri ? (
            <dl className={detailGrid}>
              <DetailRow label="저장 경로" value={detail.output_uri} copyable />
            </dl>
          ) : null}
        </DialogContent>
      </Dialog>
    </>
  );
}
