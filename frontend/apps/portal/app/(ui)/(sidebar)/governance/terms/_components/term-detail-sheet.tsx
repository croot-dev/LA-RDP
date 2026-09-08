"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { Expression } from "@/lib/api/terms";
import {
  termQueryOptions,
  useChangeExpressionStatus,
  useChangeTermStatus,
} from "@/lib/queries/terms";
import { typography } from "@/lib/ui-presets";
import { cn } from "@/lib/utils";

import { TermGraph } from "./term-graph";
import {
  getDomainLabel,
  getExpressionTypeLabel,
  getStatusLabel,
  originTone,
  statusTone,
} from "./term-ui";

/** {@link TermDetailSheet} 의 props. */
export interface TermDetailSheetProps {
  /** 열 용어. `null` 이면 드로어를 닫는다. */
  termId: number | null;
  onClose: () => void;
}

/** 표현 행의 활성 여부 토글. 삭제 대신 상태 전환만 제공. */
function ExpressionToggle({ expression }: { expression: Expression }) {
  const change = useChangeExpressionStatus();
  const active = expression.status === "ACTIVE";

  return (
    <button
      type="button"
      role="switch"
      aria-checked={active}
      aria-label={`${expression.expression} ${active ? "비활성화" : "활성화"}`}
      disabled={change.isPending}
      onClick={() =>
        change.mutate({
          expressionId: expression.expression_id,
          status: active ? "INACTIVE" : "ACTIVE",
        })
      }
      className={cn(
        "focus-visible:ring-ring/50 inline-flex h-5 w-9 shrink-0 items-center rounded-full outline-none transition-colors focus-visible:ring-2 disabled:opacity-50",
        active ? "bg-primary" : "bg-input",
      )}
    >
      <span
        className={cn(
          "size-4 rounded-full bg-white transition-transform",
          active ? "translate-x-4" : "translate-x-0.5",
        )}
      />
    </button>
  );
}

/** 표준용어 상세. 기본정보·표현 관계도·변형표현 목록 표시. */
export function TermDetailSheet({ termId, onClose }: TermDetailSheetProps) {
  const { data, isPending } = useQuery(termQueryOptions(termId));
  const changeStatus = useChangeTermStatus();
  const [selectedExpressionId, setSelectedExpressionId] = useState<number | null>(null);

  const active = data?.status === "ACTIVE";
  const selectExpression = (expressionId: number) => {
    setSelectedExpressionId(expressionId);
    requestAnimationFrame(() => {
      const row = document.getElementById(`expression-${expressionId}`);
      row?.scrollIntoView({ behavior: "smooth", block: "center" });
      row?.focus({ preventScroll: true });
    });
  };

  return (
    <DetailPageContainer
      open={termId !== null}
      onClose={onClose}
      title={data ? `${data.term_nm}` : "표준용어"}
      description={data?.description}
      busy={changeStatus.isPending}
      size="wide"
      footer={
        data ? (
          <>
            <Button
              type="button"
              variant="outline"
              disabled={changeStatus.isPending}
              onClick={() =>
                changeStatus.mutate({
                  termId: data.term_id,
                  status: active ? "INACTIVE" : "ACTIVE",
                })
              }
            >
              {active ? "비활성화" : "활성화"}
            </Button>
            <Button type="button">수정</Button>
          </>
        ) : null
      }
    >
      {isPending || !data ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-40 w-full" />
        </div>
      ) : (
        <div className="space-y-6">
          <section className="space-y-2">
            <h3 className={typography.cardTitle}>기본 정보</h3>
            {/* 2단 배치. 설명은 값이 길어 한 줄을 통째로 쓴다. */}
            <dl className="bg-muted/40 grid gap-x-8 gap-y-3 rounded-lg border p-4 sm:grid-cols-[auto_1fr_auto_1fr]">
              <dt className={typography.dataLabel}>Domain</dt>
              <dd className={typography.body}>{getDomainLabel(data.domain_cd)}</dd>
              <dt className={typography.dataLabel}>상태</dt>
              <dd>
                <StatusBadge tone={statusTone(data.status)}>
                  {getStatusLabel(data.status)}
                </StatusBadge>
              </dd>
              <dt className={typography.dataLabel}>출처</dt>
              <dd>
                <StatusBadge tone={originTone(data.origin)} dot={false}>
                  {data.origin}
                </StatusBadge>
              </dd>
              <dt className={typography.dataLabel}>수정자</dt>
              <dd className={typography.body}>{data.updated_by}</dd>
              <dt className={typography.dataLabel}>수정일</dt>
              <dd className={`${typography.body} sm:col-span-3`}>
                {data.updated_at.slice(0, 16).replace("T", " ")}
              </dd>
              <dt className={typography.dataLabel}>설명</dt>
              <dd className={`${typography.body} sm:col-span-3`}>{data.description}</dd>
            </dl>
          </section>

          <section className="space-y-2">
            <h3 className={typography.cardTitle}>검토 정보</h3>
            {data.review_comment?.trim() || data.reviewed_by || data.reviewed_at ? (
              <dl className="bg-muted/40 grid gap-x-4 gap-y-3 rounded-lg border p-4 sm:grid-cols-[auto_minmax(0,1fr)]">
                <dt className={typography.dataLabel}>검토자</dt>
                <dd className={typography.body}>{data.reviewed_by || "미기록"}</dd>
                <dt className={typography.dataLabel}>검토일</dt>
                <dd className={typography.body}>
                  {data.reviewed_at
                    ? new Intl.DateTimeFormat("ko-KR", {
                        dateStyle: "medium",
                        timeStyle: "short",
                      }).format(new Date(data.reviewed_at))
                    : "미기록"}
                </dd>
                <dt className={typography.dataLabel}>검토 의견</dt>
                <dd
                  className={`${typography.body} whitespace-pre-wrap break-words [overflow-wrap:anywhere]`}
                >
                  {data.review_comment?.trim()
                    ? data.review_comment
                    : "등록된 검토 의견이 없습니다."}
                </dd>
              </dl>
            ) : (
              <p className="text-muted-foreground rounded-lg border p-4 text-sm">
                등록된 검토 정보가 없습니다.
              </p>
            )}
          </section>

          {data.expressions.length > 0 && (
            <section className="space-y-2">
              <h3 className={typography.cardTitle}>
                표현 관계 <span className={typography.meta}>{data.expressions.length}개 표현</span>
              </h3>
              <div className="rounded-lg border p-2">
                <TermGraph term={data} onExpressionSelect={selectExpression} />
              </div>
            </section>
          )}

          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className={typography.cardTitle}>
                Expressions{" "}
                <span className={typography.meta}>{data.expressions.length}개 표현</span>
              </h3>
              <Button type="button" variant="outline" size="sm">
                + 표현 추가
              </Button>
            </div>
            <div className="overflow-hidden rounded-lg border">
              <Table>
                <TableHeader>
                  <TableRow className="bg-muted/70 hover:bg-muted/70">
                    <TableHead>표현</TableHead>
                    <TableHead>유형</TableHead>
                    <TableHead>상태</TableHead>
                    <TableHead>출처</TableHead>
                    <TableHead className="text-right">사용</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.expressions.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={5} className="text-muted-foreground py-8 text-center">
                        등록된 표현이 없습니다.
                      </TableCell>
                    </TableRow>
                  ) : (
                    data.expressions.map((expression) => (
                      <TableRow
                        key={expression.expression_id}
                        id={`expression-${expression.expression_id}`}
                        tabIndex={-1}
                        className={cn(
                          "focus-visible:ring-ring/50 outline-none focus-visible:ring-2",
                          selectedExpressionId === expression.expression_id && "bg-primary/5",
                        )}
                      >
                        <TableCell className="font-medium">{expression.expression}</TableCell>
                        <TableCell>
                          <StatusBadge tone="waiting" dot={false}>
                            {getExpressionTypeLabel(expression.expression_type)}
                          </StatusBadge>
                        </TableCell>
                        <TableCell>
                          <StatusBadge tone={statusTone(expression.status)}>
                            {getStatusLabel(expression.status)}
                          </StatusBadge>
                        </TableCell>
                        <TableCell>
                          <StatusBadge tone={originTone(expression.origin)} dot={false}>
                            {expression.origin}
                          </StatusBadge>
                        </TableCell>
                        <TableCell className="text-right">
                          <ExpressionToggle expression={expression} />
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </div>
          </section>
        </div>
      )}
    </DetailPageContainer>
  );
}
