"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { detailGrid, DetailRow } from "@/components/ardp/connection-detail";
import { DataTable } from "@/components/ardp/data-table";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Pagination } from "@/components/ardp/pagination";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import type { JobOutputRow, JobState } from "@/lib/api/jobs";
import { formatWhen } from "@/lib/format";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { jobOutputsQueryOptions, JOB_DETAILS_POLL_MS } from "@/lib/queries/jobs";

import { STAGE_LABEL } from "../../../_components/job-ui";
import { OutputPipeline } from "./output-pipeline";
import { panel } from "./panel";
import { statusLabel } from "./pipeline-data";

/** {@link OutputBrowser} 의 props. */
export interface OutputBrowserProps {
  jobId: number;
  scenario: JobState;
}

/** Job 전체의 산출물과 파일별 단계 진행. */
export function OutputBrowser({ jobId, scenario }: OutputBrowserProps) {
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [detail, setDetail] = useState<JobOutputRow | null>(null);
  const [settledSearch, setSettledSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettledSearch(search);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);
  const query = useQuery({
    ...jobOutputsQueryOptions(jobId, {
      q: settledSearch,
      page,
      size: pageSize,
    }),
    placeholderData: undefined,
    refetchInterval: scenario === "RUNNING" ? JOB_DETAILS_POLL_MS : false,
  });
  const outputs = query.data?.items ?? [];
  const inactive = scenario === "FAILED" || scenario === "CANCELED";
  return (
    <>
      <section className={panel} aria-label="산출물">
        <h2 className="mb-3 text-sm font-semibold">산출물</h2>
        <div className="mb-3 flex flex-wrap gap-2">
          <Input
            className="h-8 w-full text-xs sm:w-64"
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
        <DataTable
          rows={
            query.isError
              ? []
              : outputs.map((item, index) => ({
                  ...item,
                  rowNumber: (page - 1) * pageSize + index + 1,
                }))
          }
          isPending={query.isPending}
          rowKey={(item) => item.run_id}
          columnCount={4}
          className="[&_table]:min-w-[900px] [&_table]:table-fixed [&_table]:text-xs"
          empty={
            query.isError
              ? "조회 실패"
              : settledSearch
                ? "검색 결과 없음"
                : inactive
                  ? "미수행 · 산출물 없음"
                  : "산출물이 없습니다."
          }
          head={
            <>
              <TableHead scope="col" className="w-14 text-center">
                번호
              </TableHead>
              <TableHead scope="col">산출물 이름</TableHead>
              <TableHead scope="col" className="w-40">
                Source 이름
              </TableHead>
              <TableHead scope="col" className="w-72">
                단계 별 상태
              </TableHead>
            </>
          }
          renderRow={(item) => (
            <>
              <TableCell className="text-muted-foreground text-center tabular-nums">
                {item.rowNumber}
              </TableCell>
              <TableCell className="font-medium">
                <Button
                  variant="link"
                  className="h-auto max-w-full justify-start p-0 text-left text-xs hover:no-underline [&>span>span]:underline-offset-4 hover:[&>span>span]:underline [&_span]:cursor-pointer"
                  aria-label={`${item.input_name} 상세 보기`}
                  aria-haspopup="dialog"
                  onClick={() => setDetail(item)}
                >
                  <TruncatedFilename name={item.input_name} />
                </Button>
              </TableCell>
              <TableCell className="text-muted-foreground">
                <span className="block truncate" title={item.connection_nm ?? undefined}>
                  {item.connection_nm ?? "—"}
                </span>
              </TableCell>
              <TableCell>
                <OutputPipeline stages={item.stages} />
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
            <DialogTitle className="break-all">{detail?.input_name}</DialogTitle>
            <DialogDescription>
              {detail?.connection_nm ?? "Source 정보 없음"} · 단계별 처리 내역
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[65vh] space-y-4 overflow-y-auto">
            {detail?.stages.map((stage) => (
              <section key={stage.id} className="space-y-2 border-t pt-3">
                <h3 className="text-sm font-semibold">{STAGE_LABEL[stage.id] ?? stage.id}</h3>
                <dl className={detailGrid}>
                  <DetailRow
                    label="상태"
                    value={stage.status ? statusLabel(stage.status) : "미도달"}
                  />
                  <DetailRow
                    label="시작 시간"
                    value={stage.started_at ? formatWhen(stage.started_at, { seconds: true }) : "—"}
                  />
                  <DetailRow
                    label={stage.status === "RUNNING" ? "조회 시간" : "종료 시간"}
                    value={
                      stage.finished_at ? formatWhen(stage.finished_at, { seconds: true }) : "—"
                    }
                  />
                  <DetailRow
                    label="소요 시간"
                    value={stage.elapsed_seconds == null ? "—" : `${stage.elapsed_seconds}초`}
                  />
                </dl>
              </section>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
