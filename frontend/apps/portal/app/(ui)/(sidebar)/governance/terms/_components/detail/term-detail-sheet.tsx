"use client";

import { useQuery } from "@tanstack/react-query";
import { NetworkIcon, Trash2Icon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { DetailPageContainer } from "@/components/ardp/detail-page-container";
import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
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
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { useAlert, useConfirm } from "@/hooks/use-confirm";
import type { Expression } from "@/lib/api/terms";
import {
  termQueryOptions,
  useChangeExpressionStatus,
  useChangeTermStatus,
  useDeleteTerm,
  useDeleteExpression,
  useCreateExpression,
  useUpdateTerm,
} from "@/lib/queries/terms";
import { typography } from "@/lib/ui-presets";
import { cn } from "@/lib/utils";

import { getExpressionTypeLabel, getStatusLabel, originTone, statusTone } from "../term-ui";
import { ExpressionCreateRow } from "./expression-create-row";
import { TermBasicInfo } from "./term-basic-info";
import { TermHistory } from "./term-history";
import { TermReviewInfo } from "./term-review-info";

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

/** 표준용어 상세. 기본정보·변형표현 목록 표시. */
export function TermDetailSheet({ termId, onClose }: TermDetailSheetProps) {
  return <TermDetailContent key={termId ?? "closed"} termId={termId} onClose={onClose} />;
}

function TermDetailContent({ termId, onClose }: TermDetailSheetProps) {
  const router = useRouter();
  const { data, isPending } = useQuery(termQueryOptions(termId));
  const changeStatus = useChangeTermStatus();
  const deleteTerm = useDeleteTerm();
  const deleteExpression = useDeleteExpression();
  const createExpression = useCreateExpression();
  const updateTerm = useUpdateTerm();
  const [addingExpression, setAddingExpression] = useState(false);
  const confirm = useConfirm();
  const alert = useAlert();
  const { toast } = useToast();
  const [deleting, setDeleting] = useState(false);
  const [selectedExpressionId, setSelectedExpressionId] = useState<number | null>(null);
  const [editingTerm, setEditingTerm] = useState(false);

  // 저장하지 않은 입력이 남아 있는지. 시트를 닫을 때만 쓴다.
  const dirty = editingTerm || addingExpression;

  /** 작성 중이면 되묻고, 승인했을 때만 닫는다. */
  const closeWithGuard = async () => {
    if (dirty) {
      const approved = await confirm({
        title: "작성 중인 내용이 사라집니다.",
        description: "저장하지 않고 닫으면 입력한 내용이 저장되지 않습니다.",
        confirmLabel: "닫기",
        cancelLabel: "계속 작성",
      });
      if (!approved) return;
    }
    onClose();
  };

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
        toast({ type: "success", title: "표준용어를 삭제했습니다.", description: data.term_nm });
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

  const busy =
    changeStatus.isPending || deleting || createExpression.isPending || updateTerm.isPending;
  const selectExpression = (expressionId: number) => {
    setSelectedExpressionId(expressionId);
    requestAnimationFrame(() => {
      const row = document.getElementById(`expression-${expressionId}`);
      row?.scrollIntoView({ behavior: "smooth", block: "center" });
      row?.focus({ preventScroll: true });
    });
  };

  // 삭제는 되돌릴 수 없어 footerStart 로 닫기와 떼어 놓는다. 상태 변경은 수정 폼 안이다.
  return (
    <DetailPageContainer
      open={termId !== null}
      onClose={() => void closeWithGuard()}
      title="용어 상세"
      busy={busy}
      footerStart={
        data ? (
          <div>
            <Button
              type="button"
              variant="ghost"
              className="text-destructive hover:text-destructive"
              disabled={deleting || changeStatus.isPending || data.status === "ACTIVE"}
              onClick={() => void remove()}
            >
              <Trash2Icon className="size-4" />
              삭제
            </Button>
            {data.status === "ACTIVE" && (
              <p className="text-muted-foreground text-xs">
                활성 용어는 비활성화 후 삭제할 수 있습니다.
              </p>
            )}
          </div>
        ) : null
      }
      footer={
        data ? (
          <>
            {data.status !== "CANDIDATE" && (
              <Button
                type="button"
                variant="outline"
                disabled={dirty || busy}
                onClick={() => {
                  router.push(
                    `/governance/relations?focus=${encodeURIComponent(`term:${data.term_id}`)}`,
                  );
                  onClose();
                }}
              >
                <NetworkIcon className="size-4" />
                관계 보기
              </Button>
            )}
            <Button type="button" variant="outline" onClick={() => void closeWithGuard()}>
              닫기
            </Button>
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
        <Tabs defaultValue="details" className="gap-5">
          <TabsList aria-label="용어 상세 탭">
            <TabsTrigger value="details">상세 정보</TabsTrigger>
            <TabsTrigger value="history" disabled={dirty || busy}>
              변경 이력
            </TabsTrigger>
          </TabsList>
          <TabsContent value="details" className="space-y-6">
            <TermBasicInfo
              term={data}
              onEditingChange={setEditingTerm}
              onSave={async (input) => {
                await updateTerm.mutateAsync({ termId: data.term_id, input });
              }}
              onChangeStatus={async (status) => {
                await changeStatus.mutateAsync({ termId: data.term_id, status });
              }}
            />
            <TermReviewInfo term={data} />

            <section className="space-y-2">
              <div className="flex items-center justify-between">
                <h3 className={typography.cardTitle}>
                  Expressions{" "}
                  <span className={typography.meta}>{data.expressions.length}개 표현</span>
                </h3>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  aria-expanded={addingExpression}
                  aria-controls={`expression-create-${data.term_id}`}
                  onClick={() => {
                    setAddingExpression(true);
                    requestAnimationFrame(() => {
                      document.getElementById(`expression-input-${data.term_id}`)?.focus();
                    });
                  }}
                >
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
                    {addingExpression ? (
                      <ExpressionCreateRow
                        term={data}
                        onClose={() => {
                          setAddingExpression(false);
                          requestAnimationFrame(() => {
                            document
                              .querySelector<HTMLButtonElement>(
                                `[aria-controls="expression-create-${data.term_id}"]`,
                              )
                              ?.focus();
                          });
                        }}
                        onSave={async (input) => {
                          const saved = await createExpression.mutateAsync({
                            termId: data.term_id,
                            input,
                          });
                          setSelectedExpressionId(saved.expression_id);
                        }}
                      />
                    ) : null}

                    {data.expressions.length === 0 && !addingExpression ? (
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
          </TabsContent>
          <TabsContent value="history">
            <TermHistory termId={data.term_id} />
          </TabsContent>
        </Tabs>
      )}
    </DetailPageContainer>
  );
}
