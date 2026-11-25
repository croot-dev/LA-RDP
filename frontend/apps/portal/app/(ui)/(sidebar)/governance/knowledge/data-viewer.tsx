"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { TableCell, TableHead } from "@/components/ui/table";
import { detailOf, requestKnowledge } from "@/lib/api/client";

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
    { key: "content", long: true },
    { key: "domain_cd" },
    { key: "embedding_model" },
  ],
  domain_term: [
    { key: "term" },
    { key: "definition", long: true },
    { key: "unit" },
    { key: "domain_cd" },
  ],
  knowledge_source: [
    { key: "document", long: true },
    { key: "section_id" },
    { key: "quote", long: true },
  ],
};

function display(value: unknown): string {
  if (value == null) return "—";
  return typeof value === "string" ? value : JSON.stringify(value);
}

export function LanceViewer() {
  const [selected, setSelected] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [search, setSearch] = useState("");
  const [idDraft, setIdDraft] = useState("");
  const [idFilter, setIdFilter] = useState("");
  const [detail, setDetail] = useState<DisplayRow | null>(null);
  const tables = useQuery({
    queryKey: ["knowledge-lance-tables"],
    queryFn: ({ signal }) =>
      readJson<TableList>(requestKnowledge("governance", "v1/knowledge_lance/tables", { signal })),
    retry: false,
  });
  const names = tables.data?.tables ?? [];
  const table = names.includes(selected) ? selected : (names[0] ?? "");
  const listing = useQuery({
    queryKey: ["knowledge-lance-rows", table, page, pageSize, idFilter],
    enabled: Boolean(table),
    queryFn: ({ signal }) =>
      readJson<TableRows>(
        requestKnowledge(
          "governance",
          `v1/knowledge_lance/tables/${encodeURIComponent(table)}?offset=${(page - 1) * pageSize}&limit=${pageSize}${idFilter ? `&id=${encodeURIComponent(idFilter)}` : ""}`,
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
    <section className="bg-card space-y-4 rounded-xl border p-5">
      {tables.error && (
        <p role="alert" className="text-destructive text-sm">
          {detailOf(tables.error)}
        </p>
      )}
      {names.length > 0 && (
        <div className="flex items-center pb-1">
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
          <p className="text-muted-foreground ml-auto text-xs">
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
          <div className="bg-muted/20 space-y-3 rounded-lg border p-3">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
              <form
                className="flex min-w-0 flex-1 items-end gap-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  setIdFilter(idDraft.trim());
                  setPage(1);
                  setDetail(null);
                }}
              >
                <label className="min-w-0 flex-1 space-y-1.5 text-xs font-medium">
                  <span>전체 테이블 ID 검색</span>
                  <Input
                    className="h-9"
                    aria-label="전체 테이블 ID 검색"
                    placeholder="ID 앞부분 또는 전체 입력"
                    value={idDraft}
                    maxLength={128}
                    pattern="[A-Za-z0-9_-]+"
                    onChange={(event) => setIdDraft(event.target.value)}
                  />
                </label>
                <Button type="submit" size="sm" className="h-9 shrink-0">
                  ID 검색
                </Button>
                {idFilter && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-9 shrink-0"
                    onClick={() => {
                      setIdDraft("");
                      setIdFilter("");
                      setPage(1);
                      setDetail(null);
                    }}
                  >
                    초기화
                  </Button>
                )}
              </form>
              <label className="space-y-1.5 text-xs font-medium lg:w-64">
                <span>현재 페이지 검색</span>
                <Input
                  className="h-9 w-full"
                  aria-label="현재 페이지 검색"
                  placeholder="검색어 입력"
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                />
              </label>
            </div>
          </div>
          <DataTable
            rows={visibleRows}
            rowKey={(row) => row.number}
            columnCount={Math.max(1, visibleColumns.length)}
            isPending={listing.isPending}
            empty={search ? "현재 페이지에서 일치하는 행이 없습니다." : "표시할 행이 없습니다."}
            rowProps={(row) => ({ className: "cursor-pointer", onClick: () => setDetail(row) })}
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
                {visibleColumns.map((column) => (
                  <TableCell
                    key={column.key}
                    className={column.long ? "min-w-80 max-w-xl whitespace-normal" : undefined}
                  >
                    <span
                      className={
                        column.long
                          ? "line-clamp-2 whitespace-pre-line break-words"
                          : "block max-w-72 truncate"
                      }
                    >
                      {display(row.values[column.key])}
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
      <Dialog
        open={detail !== null}
        onOpenChange={(open) => {
          if (!open) setDetail(null);
        }}
      >
        <DialogContent className="max-h-[85dvh] overflow-y-auto sm:max-w-2xl">
          <DialogHeader>
            <DialogTitle>
              {table} · #{detail?.number}
            </DialogTitle>
            <DialogDescription>선택한 행의 전체 값입니다.</DialogDescription>
          </DialogHeader>
          <dl className="divide-y rounded-lg border text-sm">
            {detail &&
              columns.map((column) => (
                <div key={column} className="grid gap-1 p-3 sm:grid-cols-[11rem_1fr] sm:gap-4">
                  <dt className="text-muted-foreground break-all font-medium">{column}</dt>
                  <dd className="min-w-0 whitespace-pre-wrap break-words">
                    {display(detail.values[column])}
                  </dd>
                </div>
              ))}
          </dl>
        </DialogContent>
      </Dialog>
    </section>
  );
}
