"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";
import { useState } from "react";
import { Pagination } from "@/components/ardp/pagination";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableHeader,
  TableHead,
  TableRow,
  TableBody,
  TableCell,
} from "@/components/ui/table";
import { formatWhen } from "@/lib/format";
import { ruleEvidenceOptions, ruleHistoryOptions } from "@/lib/queries/rules";
import { typography } from "@/lib/ui-presets";
import { Retry } from "./rule-ui";

export function RuleEvidence({ id }: { id: number }) {
  const [page, setPage] = useState(1);
  const query = useQuery(ruleEvidenceOptions(id, page));
  return (
    <section className="space-y-2" aria-label="발견 근거">
      <h3 className={typography.cardTitle}>
        발견 근거{" "}
        {query.data ? <span className={typography.meta}>{query.data.total}건</span> : null}
      </h3>
      {query.isPending ? (
        <div role="status" aria-label="발견 근거 불러오는 중">
          <Skeleton className="h-20 w-full" />
        </div>
      ) : query.isError ? (
        <Retry error={query.error} retry={() => void query.refetch()} />
      ) : (
        <>
          {!(query.data.items ?? []).length ? (
            <p className="text-muted-foreground rounded-lg border p-4 text-sm">
              등록된 근거가 없습니다.
            </p>
          ) : (
            <div className="divide-y rounded-lg border">
              {(query.data.items ?? []).map((item) => (
                <dl
                  key={item.evidence_id}
                  className="bg-muted/40 grid gap-x-4 gap-y-3 p-4 first:rounded-t-lg last:rounded-b-lg sm:grid-cols-[auto_minmax(0,1fr)]"
                >
                  <dt className={typography.dataLabel}>근거 유형</dt>
                  <dd className={typography.body}>{item.ref_type}</dd>
                  <dt className={typography.dataLabel}>참조</dt>
                  <dd className={`${typography.mono} select-text break-all`}>{item.ref_id}</dd>
                  <dt className={typography.dataLabel}>확신도</dt>
                  <dd className={typography.body}>
                    {item.ref_confidence == null
                      ? "미기록"
                      : `${Math.round(item.ref_confidence * 100)}%`}
                  </dd>
                  <dt className={typography.dataLabel}>근거 설명</dt>
                  <dd
                    className={`${typography.body} whitespace-pre-wrap break-words [overflow-wrap:anywhere]`}
                  >
                    {item.ref_reason?.trim() ? item.ref_reason : "등록된 근거 설명이 없습니다."}
                  </dd>
                </dl>
              ))}
            </div>
          )}
          {query.data.total > 5 && (
            <Pagination
              page={page}
              pageSize={5}
              total={query.data.total}
              onPage={setPage}
              disabled={query.isFetching}
              jumpable={false}
              unit="건"
            />
          )}
        </>
      )}
    </section>
  );
}

const ACTIONS = { INSERT: "추가", UPDATE: "수정", DELETE: "삭제" };

//: 이력 행의 격자. 헤더와 각 행이 같은 정의를 써야 열이 어긋나지 않는다.
const ROW_GRID = "grid grid-cols-[1rem_8.5rem_2.5rem_minmax(0,1fr)_4rem] items-center gap-3 px-3";

const LABELS: Record<string, string> = {
  status: "상태",
  rule_nm: "규칙명",
  description: "설명",
  pattern: "검사식",
  rule_policy: "정책 분류",
  rule_type: "유형",
  term_id: "대상 용어 ID",
  domain_cd: "도메인",
  review_comment: "검토 의견",
  reviewed_by: "검토자",
  reviewed_at: "검토 시각",
  origin: "출처",
  source_ref: "출처 참조",
  updated_by: "수정자",
  updated_at: "수정 시각",
};

function valueText(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (value === "") return "(빈 값)";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

/**
 * 규칙의 변경 이력. 기본 접힘.
 *
 * @remarks
 * 펼치기 전에는 질의를 보내지 않는다. 상세를 여는 사람 다수가 이력까지 보지는
 * 않으므로, 열 때마다 받으면 쓰이지 않는 왕복이 매번 발생한다.
 */
export function RuleHistory({ ruleId }: { ruleId: number }) {
  const [open, setOpen] = useState(false);
  const [page, setPage] = useState(1);
  const query = useQuery(ruleHistoryOptions(ruleId, page, open));
  return (
    <Collapsible open={open} onOpenChange={setOpen} className="space-y-2">
      <CollapsibleTrigger asChild>
        <Button variant="ghost" className="w-full justify-between px-3">
          <span className={typography.cardTitle}>변경 이력</span>
          <ChevronRight
            className="size-4 transition-transform data-[state=open]:rotate-90"
            data-state={open ? "open" : "closed"}
            aria-hidden="true"
          />
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent className="space-y-3">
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
            {(query.data.items ?? []).length === 0 ? (
              <p className="text-muted-foreground py-8 text-center text-sm">
                변경 이력이 없습니다.
              </p>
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
                    <span>변경 항목</span>
                    <span>변경자</span>
                  </div>
                  {(query.data.items ?? []).map((change) => {
                    const snapshot = change.after ?? change.before;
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
                                  <TableHead
                                    scope="col"
                                    className="h-7 px-3 text-[11px] font-normal"
                                  >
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
                                        (change.action === "DELETE"
                                          ? change.before
                                          : change.after)?.[column],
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
              pageSize={10}
              total={query.data.total}
              onPage={setPage}
              disabled={query.isFetching}
              unit="건"
            />
          </>
        )}
      </CollapsibleContent>
    </Collapsible>
  );
}
