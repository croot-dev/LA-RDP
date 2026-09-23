"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleTrigger, CollapsibleContent } from "@/components/ui/collapsible";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import { formatWhen } from "@/lib/format";
import { termHistoryQueryOptions } from "@/lib/queries/terms";

const ACTIONS = { INSERT: "추가", UPDATE: "수정", DELETE: "삭제" };
const ROW_GRID =
  "grid grid-cols-[1rem_8.5rem_2.5rem_minmax(0,1fr)_minmax(0,1fr)_4rem] items-center gap-3 px-3";
const LABELS: Record<string, string> = {
  term_nm: "용어명",
  description: "설명",
  expression: "표현",
  expression_type: "표현 유형",
  status: "상태",
  origin: "출처",
  domain_cd: "도메인",
  review_comment: "검토 의견",
  reviewed_by: "검토자",
  reviewed_at: "검토 시각",
  term_id: "용어 ID",
  expression_id: "표현 ID",
};
function valueText(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (value === "") return "(빈 값)";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

export function TermHistory({ termId }: { termId: number }) {
  const [page, setPage] = useState(1);
  const query = useQuery(termHistoryQueryOptions(termId, page));
  return (
    <section className="space-y-3" aria-label="변경 이력">
      <h3 className="text-sm font-semibold">용어 및 표현 변경 이력</h3>
      {query.isPending ? (
        <div role="status" aria-label="변경 이력 불러오는 중">
          <Skeleton className="h-28 w-full" />
        </div>
      ) : query.isError ? (
        <div role="alert" className="space-y-2">
          <p className="text-destructive text-sm">{query.error.message}</p>
          <Button type="button" variant="outline" onClick={() => void query.refetch()}>
            다시 시도
          </Button>
        </div>
      ) : (
        <>
          {query.data.items.length === 0 ? (
            <p className="text-muted-foreground py-8 text-center text-sm">변경 이력이 없습니다.</p>
          ) : (
            <div className="overflow-x-auto rounded-md border">
              <div className="min-w-[600px] divide-y">
                <div
                  className={`${ROW_GRID} bg-muted/40 text-muted-foreground py-2 text-xs`}
                  aria-hidden="true"
                >
                  <span />
                  <span>변경 시각</span>
                  <span>작업</span>
                  <span>대상</span>
                  <span>변경 항목</span>
                  <span>변경자</span>
                </div>
                {query.data.items.map((change) => {
                  const isExpression = change.table_nm === "gov_term_expression";
                  const snapshot = change.after ?? change.before;
                  const name = valueText(
                    snapshot?.[isExpression ? "expression" : "term_nm"] ?? change.row_pk,
                  );
                  const columns =
                    change.action === "UPDATE"
                      ? (change.changed_columns ?? [])
                      : Object.keys(snapshot ?? {}).filter(
                          (key) => !["updated_at", "updated_by"].includes(key),
                        );
                  return (
                    <Collapsible key={change.change_id} className="group/history">
                      <CollapsibleTrigger
                        type="button"
                        className={`${ROW_GRID} data-[state=open]:bg-muted/30 hover:bg-muted/30 focus-visible:outline-primary w-full cursor-pointer py-2 text-left text-xs`}
                      >
                        <ChevronRight
                          className="size-3.5 transition-transform group-data-[state=open]/history:rotate-90"
                          aria-hidden="true"
                        />
                        <time
                          className="text-muted-foreground whitespace-nowrap tabular-nums"
                          dateTime={change.changed_at}
                        >
                          {formatWhen(change.changed_at, { seconds: true })}
                        </time>
                        <span
                          className={
                            change.action === "DELETE" ? "text-destructive" : "font-medium"
                          }
                        >
                          {ACTIONS[change.action]}
                        </span>
                        <span
                          className="truncate"
                          title={`${isExpression ? "표현" : "용어"} · ${name}`}
                        >
                          <span className="text-muted-foreground">
                            {isExpression ? "표현" : "용어"} ·{" "}
                          </span>
                          {name}
                        </span>
                        <span
                          className="text-muted-foreground truncate"
                          title={columns.map((column) => LABELS[column] ?? column).join(", ")}
                        >
                          {change.action === "UPDATE"
                            ? columns.map((column) => LABELS[column] ?? column).join(", ")
                            : "—"}
                        </span>
                        <span className="truncate" title={change.changed_by}>
                          {change.changed_by}
                        </span>
                      </CollapsibleTrigger>
                      <CollapsibleContent>
                        <div className="border-border/60 ml-5 border-l px-4 pb-3 pt-2">
                          <Table className="w-full table-fixed text-left text-xs">
                            <TableHeader>
                              <TableRow className="border-border/60 hover:bg-transparent">
                                <TableHead
                                  scope="col"
                                  className="text-muted-foreground h-auto w-1/5 px-2 py-1.5 font-medium"
                                >
                                  변경 항목
                                </TableHead>
                                {change.action === "UPDATE" ? (
                                  <TableHead
                                    scope="col"
                                    className="text-muted-foreground h-7 px-3 text-[11px] font-normal"
                                  >
                                    변경 전
                                  </TableHead>
                                ) : null}
                                <TableHead scope="col" className="h-7 px-3 text-[11px] font-normal">
                                  {change.action === "INSERT"
                                    ? "추가된 값"
                                    : change.action === "DELETE"
                                      ? "삭제된 값"
                                      : "변경 후"}
                                </TableHead>
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {columns.map((column) => (
                                <TableRow
                                  key={column}
                                  className="border-border/40 last:border-0 hover:bg-transparent"
                                >
                                  <TableHead
                                    scope="row"
                                    className="h-auto whitespace-normal break-words px-2 py-1.5 align-top font-medium"
                                  >
                                    {LABELS[column] ?? column}
                                  </TableHead>
                                  {change.action === "UPDATE" ? (
                                    <TableCell className="text-muted-foreground whitespace-pre-wrap break-words px-3 py-2 align-top">
                                      {valueText(change.before?.[column])}
                                    </TableCell>
                                  ) : null}
                                  <TableCell className="bg-muted/15 border-border/40 whitespace-pre-wrap break-words border-l px-3 py-2 align-top">
                                    {valueText(
                                      (change.action === "DELETE" ? change.before : change.after)?.[
                                        column
                                      ],
                                    )}
                                  </TableCell>
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        </div>
                      </CollapsibleContent>
                    </Collapsible>
                  );
                })}
              </div>
            </div>
          )}
          <Pagination
            page={page}
            pageSize={20}
            total={query.data.total}
            onPage={setPage}
            unit="건"
          />
        </>
      )}
    </section>
  );
}
