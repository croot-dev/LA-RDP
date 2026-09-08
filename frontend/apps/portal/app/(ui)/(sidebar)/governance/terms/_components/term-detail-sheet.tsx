"use client";

import { useQuery } from "@tanstack/react-query";
import { Trash2Icon } from "lucide-react";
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
import { useAlert, useConfirm } from "@/hooks/use-confirm";
import type { Expression } from "@/lib/api/terms";
import {
  termQueryOptions,
  useChangeExpressionStatus,
  useChangeTermStatus,
  useDeleteTerm,
  useDeleteExpression,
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

/** 표현 행의 활성 여부 토글. */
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
  const deleteTerm = useDeleteTerm();
  const deleteExpression = useDeleteExpression();
  const confirm = useConfirm();
  const alert = useAlert();
  const [deleting, setDeleting] = useState(false);
  const [selectedExpressionId, setSelectedExpressionId] = useState<number | null>(null);

  const remove = async (expression?: Expression) => {
    if (!data || deleting) return;
    setDeleting(true);
    try {
      const approved = await confirm({
        title: expression ? "표현 삭제" : "표준용어 삭제",
        description: expression
          ? `“${expression.expression}” 표현을 삭제하시겠습니까? 삭제 후 복구할 수 없습니다.`
          : `“${data.term_nm}” 용어와 연결된 표현 ${data.expressions.length}개를 삭제하시겠습니까? 삭제 후 복구할 수 없습니다.`,
        confirmLabel: "삭제",
        tone: "destructive",
      });
      if (!approved) return;
      if (expression) {
        await deleteExpression.mutateAsync(expression.expression_id);
        setSelectedExpressionId(null);
      } else {
        await deleteTerm.mutateAsync(data.term_id);
        onClose();
      }
    } catch (error) {
      await alert({
        title: "삭제 실패",
        description: error instanceof Error ? error.message : "삭제하지 못했습니다.",
      });
    } finally {
      setDeleting(false);
    }
  };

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
      title="용어 상세"
      busy={changeStatus.isPending || deleting}
      size="wide"
      footerStart={
        data ? (
          <Button
            type="button"
            variant="ghost"
            className="text-destructive hover:text-destructive"
            disabled={deleting || changeStatus.isPending}
            onClick={() => void remove()}
          >
            <Trash2Icon className="size-4" />
            삭제
          </Button>
        ) : null
      }
      footer={
        data ? (
          <>
            <Button
              type="button"
              variant="outline"
              disabled={changeStatus.isPending || deleting}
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
          <section className="space-y-2" aria-label="용어 및 설명">
            <h3 className={`${typography.sectionTitle} break-words [overflow-wrap:anywhere]`}>
              {data.term_nm}
            </h3>
            <p
              className={`${typography.body} whitespace-pre-wrap break-words [overflow-wrap:anywhere]`}
            >
              {data.description?.trim() ? data.description : "등록된 설명이 없습니다."}
            </p>
          </section>
          <section className="space-y-2">
            <h3 className={typography.cardTitle}>기본 정보</h3>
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
                    <TableHead className="w-10">
                      <span className="sr-only">삭제</span>
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {data.expressions.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={6} className="text-muted-foreground py-8 text-center">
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
                        <TableCell className="text-right">
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon-sm"
                            className="text-destructive hover:text-destructive"
                            disabled={deleting}
                            aria-label={`${expression.expression} 삭제`}
                            title="표현 삭제"
                            onClick={() => void remove(expression)}
                          >
                            <Trash2Icon className="size-4" />
                          </Button>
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
