"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { TableCell, TableRow } from "@/components/ui/table";
import { useFieldErrors } from "@/hooks/use-field-errors";
import { useFormSubmit } from "@/hooks/use-form-submit";
import type { ExpressionCreate, TermDetail } from "@/lib/api/terms";
import { expressionTypesQueryOptions } from "@/lib/queries/terms";

import { getExpressionTypeLabel, STATUS_OPTIONS } from "../term-ui";
import { validateExpressionDraft } from "./expression-form";

export function ExpressionCreateRow({
  term,
  onSave,
  onClose,
}: {
  term: TermDetail;
  onSave: (input: ExpressionCreate) => Promise<void>;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<ExpressionCreate>({
    expression: "",
    expression_type: "",
    status: "ACTIVE",
  });
  const { toast } = useToast();
  const types = useQuery(expressionTypesQueryOptions());
  const { errors, validate, clearField } = useFieldErrors<ExpressionCreate>((value) =>
    validateExpressionDraft(value, term.expressions, types.data ?? []),
  );
  const { submitting, error, handleSubmit, clearError } = useFormSubmit(async () => {
    if (!validate(draft)) return;
    const input = { ...draft, expression: draft.expression.trim() };
    await onSave(input);
    toast({ type: "success", title: "표현을 추가했습니다.", description: input.expression });
    onClose();
  });

  function setField<K extends keyof ExpressionCreate>(key: K, value: ExpressionCreate[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
    clearField(key);
    clearError();
  }

  const inputId = `expression-input-${term.term_id}`;
  const typeId = `expression-type-${term.term_id}`;
  const formId = `expression-form-${term.term_id}`;

  return (
    <>
      <TableRow id={`expression-create-${term.term_id}`} className="bg-muted/30">
        <TableCell className="min-w-40 align-top">
          <form id={formId} onSubmit={handleSubmit} aria-label="표현 추가">
            <Input
              id={inputId}
              value={draft.expression}
              maxLength={200}
              disabled={submitting}
              placeholder="추가할 표현 입력"
              aria-label="추가할 표현"
              onChange={(event) => setField("expression", event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && event.nativeEvent.isComposing) event.preventDefault();
              }}
              aria-required="true"
              aria-invalid={Boolean(errors.expression)}
              aria-describedby={errors.expression ? `${inputId}-error` : undefined}
            />
          </form>
          {errors.expression ? (
            <p id={`${inputId}-error`} className="text-destructive mt-1 whitespace-normal text-xs">
              {errors.expression}
            </p>
          ) : null}
        </TableCell>
        <TableCell className="align-top">
          <Select
            value={draft.expression_type}
            onValueChange={(value) => setField("expression_type", value)}
            disabled={types.isPending || types.isError || submitting}
          >
            <SelectTrigger
              id={typeId}
              className="w-full min-w-28"
              aria-label="표현 유형"
              aria-required="true"
              aria-invalid={Boolean(errors.expression_type)}
              aria-describedby={errors.expression_type ? `${typeId}-error` : undefined}
            >
              <SelectValue placeholder={types.isPending ? "불러오는 중…" : "유형 선택"} />
            </SelectTrigger>
            <SelectContent>
              {types.data?.map((type) => (
                <SelectItem key={type.code} value={type.code} title={type.description}>
                  {getExpressionTypeLabel(type.code)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {errors.expression_type ? (
            <p id={`${typeId}-error`} className="text-destructive mt-1 whitespace-normal text-xs">
              {errors.expression_type}
            </p>
          ) : null}
        </TableCell>
        <TableCell className="align-top">
          <Select
            value={draft.status}
            disabled={submitting}
            onValueChange={(value) => {
              if (value === "ACTIVE" || value === "INACTIVE" || value === "REJECTED")
                setField("status", value);
            }}
          >
            <SelectTrigger className="min-w-24" aria-label="표현 상태">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {STATUS_OPTIONS.filter((option) => option.code !== "CANDIDATE").map((option) => (
                <SelectItem key={option.code} value={option.code}>
                  {option.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </TableCell>
        <TableCell>
          <StatusBadge tone="waiting" dot={false}>
            LEGACY
          </StatusBadge>
        </TableCell>
        <TableCell colSpan={2} className="align-top">
          <div className="flex h-9 items-center justify-end gap-1">
            <Button
              type="submit"
              form={formId}
              variant="outline"
              size="xs"
              aria-label={submitting ? "표현 추가 중" : "표현 추가"}
              title="표현 추가"
              disabled={submitting || types.isPending || types.isError || !types.data?.length}
            >
              {submitting ? "추가 중…" : "추가"}
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="xs"
              className="text-muted-foreground"
              aria-label="표현 추가 취소"
              title="취소"
              disabled={submitting}
              onClick={onClose}
            >
              취소
            </Button>
          </div>
        </TableCell>
      </TableRow>
      {types.isError || (!types.isPending && !types.data?.length) || error ? (
        <TableRow className="bg-muted/30">
          <TableCell colSpan={6} className="whitespace-normal">
            {types.isError ? (
              <div
                role="alert"
                className="text-destructive flex flex-wrap items-center gap-2 text-xs"
              >
                표현 유형을 불러오지 못했습니다.
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={types.isFetching || submitting}
                  onClick={() => void types.refetch()}
                >
                  다시 시도
                </Button>
              </div>
            ) : !types.isPending && !types.data?.length ? (
              <p role="status" className="text-muted-foreground text-xs">
                등록 가능한 표현 유형이 없습니다.
              </p>
            ) : null}
            {error ? (
              <p role="alert" className="text-destructive text-xs">
                {error}
              </p>
            ) : null}
          </TableCell>
        </TableRow>
      ) : null}
    </>
  );
}
