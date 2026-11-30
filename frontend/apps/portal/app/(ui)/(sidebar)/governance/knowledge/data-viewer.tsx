"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Search, X } from "lucide-react";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TableCell, TableHead } from "@/components/ui/table";
import { detailOf, requestKnowledge } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { readKnowledgeJson as readJson } from "./knowledge-api";

type TableList = { path: string; tables: string[] };
type TableRows = {
  table: string;
  columns: string[];
  rows: Record<string, unknown>[];
  total: number;
};
type DisplayRow = { number: number; values: Record<string, unknown> };
type ViewColumn = { key: string; long?: boolean };

const VIEW_COLUMNS: Record<string, ViewColumn[]> = {
  domain_knowledge: [
    { key: "knowledge_id" },
    { key: "content", long: true },
  ],
  domain_term: [
    { key: "term_id" },
    { key: "term" },
    { key: "definition", long: true },
    { key: "unit" },
  ],
  knowledge_source: [
    { key: "knowledge_id" },
    { key: "document", long: true },
    { key: "quote", long: true },
  ],
  term_source: [
    { key: "term_id" },
    { key: "document", long: true },
    { key: "record", long: true },
  ],
};

function display(value: unknown): string {
  if (value == null) return "—";
  return typeof value === "string" ? value : JSON.stringify(value);
}

/**
 * GD LanceDB 표 미리보기.
 *
 * @param groupId - 지정 시 그 지식 그룹이 만든 행만 조회. 서버가 그룹의 `job_id` 로 거른다
 * @param embedded - 대화상자 안에 둘 때 카드 테두리 생략
 */
export function LanceViewer({
  groupId,
  embedded = false,
}: {
  groupId?: number;
  embedded?: boolean;
}) {
  const [selected, setSelected] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [search, setSearch] = useState("");
  const [idDraft, setIdDraft] = useState("");
  const [idFilter, setIdFilter] = useState("");
  const [searchBy, setSearchBy] = useState<"id" | "content">("id");
  const [detail, setDetail] = useState<DisplayRow | null>(null);
  const tables = useQuery({
    queryKey: ["knowledge-lance-tables"],
    queryFn: ({ signal }) =>
      readJson<TableList>(requestKnowledge("governance", "gd_tables", { signal })),
    retry: false,
  });
  const names = tables.data?.tables ?? [];
  const table = names.includes(selected) ? selected : (names[0] ?? "");
  const listing = useQuery({
    queryKey: ["knowledge-lance-rows", table, page, pageSize, idFilter, groupId ?? "all"],
    enabled: Boolean(table),
    queryFn: ({ signal }) =>
      readJson<TableRows>(
        requestKnowledge(
          "governance",
          `${groupId === undefined ? "gd_tables" : `gd_groups/${groupId}/tables`}/${encodeURIComponent(table)}?offset=${(page - 1) * pageSize}&limit=${pageSize}${idFilter ? `&id=${encodeURIComponent(idFilter)}` : ""}`,
          { signal },
        ),
      ),
    retry: false,
  });
  const columns = listing.data?.columns ?? [];
  const visibleColumns = (VIEW_COLUMNS[table] ?? columns.map((key) => ({ key }))).filter(
    ({ key }) => columns.includes(key),
  );
  const rows: DisplayRow[] = (listing.data?.rows ?? []).map((values, index) => ({
    number: (page - 1) * pageSize + index + 1,
    values,
  }));
  const keyword = search.trim().toLocaleLowerCase();
  const visibleRows = keyword
    ? rows.filter((row) =>
        columns.some((column) => display(row.values[column]).toLocaleLowerCase().includes(keyword)),
      )
    : rows;

  return (
    <section className={embedded ? "min-w-0 space-y-4" : "bg-card space-y-4 rounded-xl border p-5"}>
      {tables.error && (
        <p role="alert" className="text-destructive text-sm">
          {detailOf(tables.error)}
        </p>
      )}
      {names.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 pb-1">
          <ButtonGroup aria-label="Lance 테이블 필터">
            {names.map((name) => (
              <Button
                key={name}
                type="button"
                aria-pressed={table === name}
                variant="outline"
                className={table === name ? "border-primary bg-secondary" : undefined}
                size="sm"
                onClick={() => {
                  setSelected(name);
                  setPage(1);
                  setSearch("");
                  setIdDraft("");
                  setIdFilter("");
                  setDetail(null);
                }}
              >
                {name}
              </Button>
            ))}
          </ButtonGroup>
          <p
            className="text-muted-foreground ml-auto max-w-full truncate text-xs"
            title={tables.data?.path}
          >
            {tables.data?.path ?? "테이블을 불러오는 중입니다."}
          </p>
        </div>
      )}
      {!tables.isPending && !tables.error && names.length === 0 && (
        <p className="text-muted-foreground text-sm">아직 생성된 Lance 테이블이 없습니다.</p>
      )}
      {listing.error && (
        <p role="alert" className="text-destructive text-sm">
          {detailOf(listing.error)}
        </p>
      )}
      {table && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-muted-foreground text-sm" aria-live="polite">
              {search
                ? `현재 페이지 ${rows.length}건 중 ${visibleRows.length}건`
                : `${(listing.data?.total ?? 0).toLocaleString()}건`}
            </div>
            <form
              className="flex w-full flex-wrap items-center gap-2 sm:w-auto"
              onSubmit={(event) => {
                event.preventDefault();
                if (searchBy === "id") {
                  setIdFilter(idDraft.trim());
                  setPage(1);
                } else setSearch(idDraft.trim());
                setDetail(null);
              }}
            >
              <Select
                value={searchBy}
                onValueChange={(value) => {
                  setSearchBy(value as "id" | "content");
                  setIdDraft("");
                  setSearch("");
                  if (idFilter) setPage(1);
                  setIdFilter("");
                  setDetail(null);
                }}
              >
                <SelectTrigger className="h-9 w-24" aria-label="검색 기준">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="id">ID</SelectItem>
                  <SelectItem value="content">내용</SelectItem>
                </SelectContent>
              </Select>
              <div className="relative min-w-40 flex-1 sm:w-72">
                <Search
                  aria-hidden="true"
                  className="text-muted-foreground pointer-events-none absolute left-3 top-2.5 size-4"
                />
                <Input
                  className="h-9 pl-9 pr-9"
                  aria-label={searchBy === "id" ? "ID 검색" : "현재 페이지 내용 검색"}
                  placeholder={
                    searchBy === "id" ? "ID 전체 또는 앞부분 입력" : "현재 페이지에서 내용 찾기"
                  }
                  value={idDraft}
                  maxLength={searchBy === "id" ? 128 : undefined}
                  pattern={searchBy === "id" ? "[A-Za-z0-9_-]+" : undefined}
                  onChange={(event) => setIdDraft(event.target.value)}
                />
                {(idDraft || idFilter || search) && (
                  <button
                    type="button"
                    aria-label="검색 초기화"
                    className="text-muted-foreground hover:text-foreground absolute right-2 top-1.5 rounded p-1"
                    onClick={() => {
                      setIdDraft("");
                      setSearch("");
                      if (idFilter) setPage(1);
                      setIdFilter("");
                      setDetail(null);
                    }}
                  >
                    <X className="size-4" />
                  </button>
                )}
              </div>
              <Button type="submit" size="sm" className="h-9">
                검색
              </Button>
            </form>
          </div>
          <DataTable
            rows={visibleRows}
            rowKey={(row) => row.number}
            columnCount={Math.max(1, visibleColumns.length)}
            isPending={listing.isPending}
            empty={search ? "현재 페이지에서 일치하는 행이 없습니다." : "표시할 행이 없습니다."}
            rowProps={(row) => ({
              className: "cursor-pointer",
              selected: row.number === detail?.number,
              onClick: () => setDetail((current) => (current?.number === row.number ? null : row)),
            })}
            renderExpanded={(row) =>
              row.number === detail?.number ? (
                <dl className="bg-card mx-4 my-3 divide-y rounded-lg border text-sm">
                  {columns.map((column) => (
                    <div key={column} className="grid gap-1 p-3 sm:grid-cols-[11rem_1fr] sm:gap-4">
                      <dt className="text-muted-foreground break-all font-medium">{column}</dt>
                      <dd className="min-w-0 whitespace-pre-wrap break-words">
                        {display(row.values[column])}
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : null
            }
            // 대화상자 안에 둘 때는 높이를 묶는다. 쪽 이동은 스크롤 밖에 둔다.
            className={embedded ? "max-h-[28rem] overflow-auto" : undefined}
            head={
              <>
                {visibleColumns.map((column) => (
                  <TableHead key={column.key} className={column.long ? "min-w-80" : undefined}>
                    {column.key}
                  </TableHead>
                ))}
              </>
            }
            renderRow={(row) => (
              <>
                {visibleColumns.map((column, index) => (
                  <TableCell
                    key={column.key}
                    className={column.long ? "min-w-80 max-w-xl whitespace-normal" : undefined}
                  >
                    <span className="flex min-w-0 items-start gap-1.5">
                      {index === 0 && (
                        <ChevronRight
                          aria-hidden="true"
                          className={cn(
                            "text-muted-foreground mt-0.5 size-4 shrink-0 transition-transform",
                            row.number === detail?.number && "rotate-90",
                          )}
                        />
                      )}
                      <span
                        className={
                          column.long
                            ? "line-clamp-2 whitespace-pre-line break-words"
                            : "block max-w-72 truncate"
                        }
                      >
                        {display(row.values[column.key])}
                      </span>
                    </span>
                  </TableCell>
                ))}
              </>
            )}
          />
          <Pagination
            page={page}
            pageSize={pageSize}
            total={listing.data?.total ?? 0}
            unit="행"
            onPage={(next) => {
              setPage(next);
              setDetail(null);
            }}
            onPageSize={(next) => {
              setPageSize(next);
              setPage(1);
              setDetail(null);
            }}
            disabled={listing.isFetching}
          />
        </>
      )}
    </section>
  );
}
