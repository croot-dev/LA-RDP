"use client";

import { Search } from "lucide-react";

import { DataTable } from "@/components/ardp/data-table";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Pagination } from "@/components/ardp/pagination";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import type { LineageDocument } from "@/lib/api/lineage";

import { documentName } from "./model";

/** {@link Explorer} 의 props. */
export interface ExplorerProps {
  documents: LineageDocument[];
  total: number | null;
  /** 문서 수가 조회 상한까지만 센 값인지 */
  truncated: boolean;
  isPending: boolean;
  isFetching: boolean;
  error: Error | null;
  onRetry: () => void;
  search: string;
  onSearch: (value: string) => void;
  /** 검색어가 적용된 상태인지. 빈 결과 문구를 가름 */
  searched: boolean;
  selectedId: string | null;
  onSelect: (sourceId: string) => void;
  page: number;
  pageSize: number;
  onPage: (page: number) => void;
}

/**
 * 원천 문서 목록.
 *
 * @remarks
 * 검색은 서버 계약상 `source_path` 부분일치. 이름 검색으로 안내하지 않음. 문서·테이블 유형
 * 필터는 구분할 필드가 없어 두지 않음.
 */
export function Explorer({
  documents,
  total,
  truncated,
  isPending,
  isFetching,
  error,
  onRetry,
  search,
  onSearch,
  searched,
  selectedId,
  onSelect,
  page,
  pageSize,
  onPage,
}: ExplorerProps) {
  return (
    <div className="flex h-full min-h-0 flex-col gap-3">
      {/* <div className="space-y-0.5">
        <h2 className="text-sm font-semibold">원천 문서</h2>
      </div> */}
      <div className="relative">
        <Search
          aria-hidden="true"
          className="text-muted-foreground absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2"
        />
        <Input
          className="h-8 pl-8 text-xs"
          aria-label="원천 경로 검색"
          placeholder="원천 경로 검색"
          value={search}
          onChange={(event) => onSearch(event.target.value)}
        />
      </div>
      {total !== null ? (
        <p className="text-muted-foreground text-xs tabular-nums">
          전체 {total.toLocaleString("ko-KR")}개{truncated ? " (조회 상한까지 집계)" : ""}
        </p>
      ) : null}
      {error ? <ErrorRetry variant="inline" message={error.message} onRetry={onRetry} /> : null}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <DataTable
          rows={error ? [] : documents}
          rowKey={(item) => item.source_id}
          columnCount={1}
          isPending={isPending}
          empty={
            error ? "조회 실패" : searched ? "검색 결과가 없습니다." : "기록된 문서가 없습니다."
          }
          className="[&_table]:table-fixed [&_table]:text-xs [&_td]:py-2"
          rowProps={(item) => ({
            selected: item.source_id === selectedId,
            onClick: () => onSelect(item.source_id),
            className: "cursor-pointer data-[state=selected]:bg-primary/5",
          })}
          head={<TableHead>문서</TableHead>}
          renderRow={(item) => (
            <TableCell
              className={
                item.source_id === selectedId
                  ? "border-l-primary border-l-2"
                  : "border-l-2 border-l-transparent"
              }
            >
              <button
                type="button"
                aria-pressed={item.source_id === selectedId}
                className="focus-visible:ring-ring flex w-full min-w-0 items-start gap-2 rounded text-left outline-none focus-visible:ring-2"
                onClick={(event) => {
                  event.stopPropagation();
                  onSelect(item.source_id);
                }}
              >
                <span className="min-w-0 flex-1 space-y-0.5">
                  <span className="block font-medium">
                    <TruncatedFilename name={documentName(item)} />
                  </span>
                  <span className="text-muted-foreground block truncate" title={item.source_path}>
                    {item.source_path || "경로 기록 없음"}
                  </span>
                </span>
              </button>
            </TableCell>
          )}
        />
      </div>
      <Pagination
        page={page}
        pageSize={pageSize}
        total={total ?? 0}
        jumpable={false}
        disabled={isFetching || Boolean(error)}
        onPage={onPage}
        className="[&_p]:text-xs"
      />
    </div>
  );
}
