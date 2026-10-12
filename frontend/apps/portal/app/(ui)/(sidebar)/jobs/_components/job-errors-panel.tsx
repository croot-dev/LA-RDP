"use client";

import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Search } from "lucide-react";
import { useEffect, useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Pagination } from "@/components/ardp/pagination";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import { formatWhen } from "@/lib/format";
import { DEFAULT_PAGE_SIZE } from "@/lib/pagination";
import { jobErrorsQueryOptions } from "@/lib/queries/jobs";

import { ErrorMessage } from "./job-error-message";

import { STAGE_LABEL } from "./job-ui";

export interface JobErrorsPanelProps {
  jobId: number;
  initialStageId?: string;
  live?: boolean;
}

/** 상세와 다이얼로그가 공유하는 현재 실패 run 목록. 필터·쪽 나눔은 서버가 수행한다. */
export function JobErrorsPanel({ jobId, initialStageId = "", live = false }: JobErrorsPanelProps) {
  const [stages, setStages] = useState<string[]>(() => (initialStageId ? [initialStageId] : []));
  const [fileName, setFileName] = useState("");
  const [settledName, setSettledName] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSettledName(fileName);
      setPage(1);
    }, 500);
    return () => clearTimeout(timer);
  }, [fileName]);

  const query = useQuery(
    jobErrorsQueryOptions(
      jobId,
      {
        stage_id: stages.join(","),
        file_name: settledName,
        page,
        size: pageSize,
      },
      { live },
    ),
  );

  // 재시도 성공으로 마지막 페이지가 사라지면 남아 있는 마지막 페이지를 조회한다.
  useEffect(() => {
    if (
      query.data &&
      !query.isPlaceholderData &&
      !query.isFetching &&
      page > query.data.total_pages
    ) {
      setPage(Math.max(1, query.data.total_pages));
    }
  }, [query.data, query.isPlaceholderData, query.isFetching, page]);

  const filtered = stages.length > 0 || settledName.trim() !== "";
  const reset = () => {
    setStages([]);
    setFileName("");
    setSettledName("");
    setPage(1);
  };
  return (
    <section aria-label="현재 오류 내역" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold">현재 오류 내역</h2>
          <p className="text-muted-foreground mt-1 text-xs">
            최신 시도가 실패한 run만 표시합니다. 재시도에 성공하면 목록에서 제외됩니다.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw className={query.isFetching ? "animate-spin" : undefined} />
          새로고침
        </Button>
      </div>
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="오류 단계 필터">
        <Button
          type="button"
          size="xs"
          variant={stages.length === 0 ? "secondary" : "outline"}
          aria-pressed={stages.length === 0}
          onClick={() => {
            setStages([]);
            setPage(1);
          }}
        >
          전체 단계
        </Button>
        {Object.entries(STAGE_LABEL).map(([id, label]) => (
          <Button
            key={id}
            type="button"
            size="xs"
            variant={stages.includes(id) ? "secondary" : "outline"}
            aria-pressed={stages.includes(id)}
            onClick={() => {
              setStages((current) =>
                current.includes(id) ? current.filter((stage) => stage !== id) : [...current, id],
              );
              setPage(1);
            }}
          >
            {label}
          </Button>
        ))}
        <div className="relative w-full sm:ml-auto sm:w-64">
          <Search
            aria-hidden="true"
            className="text-muted-foreground pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2"
          />
          <Input
            aria-label="오류 원본 파일명 또는 이슈 검색"
            placeholder="원본 파일명 / 이슈 검색"
            value={fileName}
            onChange={(event) => setFileName(event.target.value)}
            className="h-8 pl-9 text-xs"
          />
        </div>
        {filtered || fileName ? (
          <Button type="button" size="xs" variant="ghost" onClick={reset}>
            필터 초기화
          </Button>
        ) : null}
      </div>
      {query.isError ? (
        <ErrorRetry
          message={query.error.message}
          variant={query.data ? "inline" : "block"}
          onRetry={() => void query.refetch()}
        />
      ) : null}
      {!query.isError || query.data ? (
        <div aria-busy={query.isFetching} className="space-y-3">
          <DataTable
            rows={query.data?.items ?? []}
            rowKey={(row) => row.run_id}
            columnCount={5}
            isPending={query.isPending}
            empty={filtered ? "조건에 맞는 현재 오류가 없습니다." : "현재 실패한 run이 없습니다."}
            className="overflow-x-auto [&_table]:min-w-[700px] [&_table]:table-fixed [&_table]:text-xs"
            head={
              <>
                <TableHead>단계</TableHead>
                <TableHead className="w-1/4">원본</TableHead>
                <TableHead className="w-2/5">오류 메시지</TableHead>
                <TableHead className="text-right">재시도</TableHead>
                <TableHead>발생시간</TableHead>
              </>
            }
            renderRow={(row) => (
              <>
                <TableCell className="whitespace-nowrap">
                  {STAGE_LABEL[row.stage_id] ?? row.stage_id}
                </TableCell>
                <TableCell className="min-w-0">
                  {row.file_name ? (
                    <TruncatedFilename name={row.file_name} />
                  ) : (
                    <span className="text-muted-foreground block truncate">중복 or 이름 없음</span>
                  )}
                </TableCell>
                <TableCell>
                  <ErrorMessage row={row} />
                </TableCell>
                <TableCell className="text-right tabular-nums">{row.retry_count}회</TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">
                  {row.completed_at
                    ? formatWhen(row.completed_at, { seconds: true })
                    : "시각 정보 없음"}
                </TableCell>
              </>
            )}
          />
          {query.data ? (
            <Pagination
              page={page}
              pageSize={pageSize}
              total={query.data.total}
              disabled={query.isFetching}
              onPage={setPage}
              onPageSize={(size) => {
                setPageSize(size);
                setPage(1);
              }}
            />
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
