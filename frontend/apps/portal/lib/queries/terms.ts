import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  changeExpressionStatus,
  changeTermStatus,
  createTerm,
  updateTerm,
  type TermUpdate,
  createExpression,
  type ExpressionCreate,
  deleteTerm,
  deleteExpression,
  getTerm,
  getTermHistory,
  listExpressionTypes,
  listTerms,
  type TermListParams,
  type TermStatus,
} from "@/lib/api/terms";

/**
 * 표준용어 캐시 키. 키를 아는 유일한 자리.
 *
 * @remarks
 * 화면이 키를 직접 사용하면 무효화 지점이 분산되고, 누락 시 목록 미갱신으로만 노출.
 */
const TERMS = "terms";

/** 코드표 캐시 키. 목록·상세와 무효화 시점이 달라 분리. */
const CODES = "governance-codes";

export function useUpdateTerm() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ termId, input }: { termId: number; input: TermUpdate }) =>
      updateTerm(termId, input),
    onSuccess: async (term) => {
      client.setQueryData([TERMS, "detail", term.term_id], term);
      await client.invalidateQueries({ queryKey: [TERMS, "list"] });
      await client.invalidateQueries({ queryKey: ["governance-relations"] });
      await client.invalidateQueries({ queryKey: [TERMS, "history", term.term_id] });
    },
  });
}

export function useCreateTerm() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: createTerm,
    onSuccess: async (term) => {
      client.setQueryData([TERMS, "detail", term.term_id], term);
      await client.invalidateQueries({ queryKey: [TERMS, "list"] });
      await client.invalidateQueries({ queryKey: ["governance-relations"] });
    },
  });
}

export function useCreateExpression() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ termId, input }: { termId: number; input: ExpressionCreate }) =>
      createExpression(termId, input),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: [TERMS] }),
        client.invalidateQueries({ queryKey: ["governance-relations"] }),
      ]),
  });
}

export function useDeleteTerm() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: deleteTerm,
    onSuccess: async (_, termId) => {
      client.removeQueries({ queryKey: [TERMS, "detail", termId] });
      await client.invalidateQueries({ queryKey: [TERMS, "list"] });
      await client.invalidateQueries({ queryKey: ["governance-relations"] });
    },
  });
}

export function useDeleteExpression() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: deleteExpression,
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: [TERMS] }),
        client.invalidateQueries({ queryKey: ["governance-relations"] }),
      ]),
  });
}

export function termsQueryOptions(params: TermListParams) {
  return queryOptions({
    queryKey: [TERMS, "list", params],
    queryFn: () => listTerms(params),
  });
}

export function termQueryOptions(termId: number | null) {
  return queryOptions({
    queryKey: [TERMS, "detail", termId],
    queryFn: () => getTerm(termId as number),
    enabled: termId !== null,
    // 후보 표현은 후보 관리 화면의 대상이라 용어 상세에서 제외.
    select: (term) => ({
      ...term,
      expressions: term.expressions.filter((expression) => expression.status !== "CANDIDATE"),
    }),
  });
}

export function termHistoryQueryOptions(termId: number, page: number, expressionId?: number) {
  return queryOptions({
    queryKey: [TERMS, "history", termId, { page, expressionId }],
    queryFn: () => getTermHistory(termId, page, expressionId),
  });
}

export function expressionTypesQueryOptions() {
  return queryOptions({
    queryKey: [CODES, "expression-types"],
    queryFn: listExpressionTypes,
    staleTime: 5 * 60_000,
  });
}

/**
 * 표현의 활성·비활성 전환.
 *
 * @remarks
 * 목록의 표현 수와 상세가 함께 바뀌므로 `TERMS` 전체를 무효화한다.
 */
export function useChangeExpressionStatus() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ expressionId, status }: { expressionId: number; status: TermStatus }) =>
      changeExpressionStatus(expressionId, status),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: [TERMS] }),
        client.invalidateQueries({ queryKey: ["governance-relations"] }),
      ]),
  });
}

export function useChangeTermStatus() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ termId, status }: { termId: number; status: TermStatus }) =>
      changeTermStatus(termId, status),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: [TERMS] }),
        client.invalidateQueries({ queryKey: ["governance-relations"] }),
      ]),
  });
}
