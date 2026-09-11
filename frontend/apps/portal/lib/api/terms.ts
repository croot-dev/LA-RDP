/* eslint-disable @typescript-eslint/no-explicit-any */

import { apiClient, detailOf } from "@/lib/api/client";

/** 용어·표현의 상태. `ardp-governance` 의 `*_status_known` CHECK 와 같은 값. */
export type TermStatus = "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";

/** 이 줄이 어디서 왔나. `gov_origin` 코드표와 같은 값. */
export type TermOrigin = "AGENT" | "EXPERT" | "LEGACY";

export interface Expression {
  expression_id: number;
  term_id: number;
  expression: string;
  expression_type: string;
  status: TermStatus;
  origin: TermOrigin;
}

export interface Term {
  term_id: number;
  domain_cd: string;
  term_nm: string;
  description: string;
  status: TermStatus;
  origin: TermOrigin;
  expression_count: number;
  updated_at: string;
  updated_by: string;
  /** 검색어에 걸린 표현. `q` 로 조회했을 때만 채워진다. */
  matched_expressions: string[];
}

export interface TermDetail extends Term {
  expressions: Expression[];
  /** 최근 검토 정보. 검토 전이거나 이전 API 응답에서는 비어 있을 수 있다. */
  review_comment?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
}

export interface TermPage {
  items: Term[];
  total: number;
  page: number;
  size: number;
}

export interface Code {
  code: string;
  description: string;
}

export interface Domain extends Code {
  name: string;
}

export interface TermListParams {
  q?: string;
  domain_cd?: string;
  /** 비우면 전체. 여러 상태는 각각 조회해 합친다 (백엔드가 단일 값만 받음). */
  status?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  size?: number;
}

/**
 * `ardp-app-api` 가 governance 를 `{rest}` 로 중계해 응답 타입이 계약에 없다.
 *
 * @remarks
 * 계약이 생기면 `apiClient` 의 생성 타입으로 교체하고 이 단언을 제거한다.
 */
const GOVERNANCE = "/api/v1/governance";

export interface TermCreate {
  domain_cd: string;
  term_nm: string;
  description: string;
}

export type TermUpdate = Pick<TermCreate, "term_nm" | "description">;

export async function updateTerm(termId: number, input: TermUpdate): Promise<TermDetail> {
  const { data, error, response } = await apiClient.PATCH(
    `${GOVERNANCE}/terms/${termId}` as any,
    { body: { term_nm: input.term_nm, description: input.description } } as any,
  );
  if (!response.ok || !data) {
    throw new Error(error ? detailOf(error) : "기본정보를 수정하지 못했습니다.");
  }
  return data as TermDetail;
}

export interface ExpressionCreate {
  expression: string;
  expression_type: string;
  status?: Exclude<TermStatus, "CANDIDATE">;
}

export async function createExpression(
  termId: number,
  input: ExpressionCreate,
): Promise<Expression> {
  const { data, error, response } = await apiClient.POST(
    `${GOVERNANCE}/terms/${termId}/expressions` as any,
    { body: input } as any,
  );
  if (!response.ok || !data) {
    throw new Error(error ? detailOf(error) : "표현을 추가하지 못했습니다.");
  }
  return data as Expression;
}

export async function createTerm(input: TermCreate): Promise<TermDetail> {
  const { data, error, response } = await apiClient.POST(
    `${GOVERNANCE}/terms` as any,
    { body: input } as any,
  );
  if (!response.ok || !data) {
    throw new Error(error ? detailOf(error) : "용어를 등록하지 못했습니다.");
  }
  return data as TermDetail;
}

export async function deleteTerm(termId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE(`${GOVERNANCE}/terms/${termId}` as any);
  if (!response.ok)
    throw new Error(
      error && typeof error === "object" && "detail" in error && typeof error.detail === "string"
        ? error.detail
        : "용어를 삭제하지 못했습니다.",
    );
}

export async function deleteExpression(expressionId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE(
    `${GOVERNANCE}/expressions/${expressionId}` as any,
  );
  if (!response.ok)
    throw new Error(
      error && typeof error === "object" && "detail" in error && typeof error.detail === "string"
        ? error.detail
        : "표현을 삭제하지 못했습니다.",
    );
}

export async function listTerms(params: TermListParams): Promise<TermPage> {
  const query = new URLSearchParams();
  for (const [key, raw] of Object.entries(params)) {
    if (raw !== undefined && raw !== "") query.set(key, String(raw));
  }
  const path = `${GOVERNANCE}/terms?${query.toString()}` as const;
  const { data, error } = await apiClient.GET(path as any);

  if (error || !data) throw new Error("표준용어 목록을 불러오지 못했습니다.");
  return data as TermPage;
}

export async function getTerm(termId: number): Promise<TermDetail> {
  const path = `${GOVERNANCE}/terms/${termId}` as const;
  const { data, error } = await apiClient.GET(path as any);

  if (error || !data) throw new Error("표준용어 상세를 불러오지 못했습니다.");
  return data as TermDetail;
}

export async function listDomains(): Promise<Domain[]> {
  const { data, error } = await apiClient.GET(`${GOVERNANCE}/domains` as any);

  if (error || !data) throw new Error("Domain 목록을 불러오지 못했습니다.");
  return data as Domain[];
}

export async function listExpressionTypes(): Promise<Code[]> {
  const { data, error } = await apiClient.GET(`${GOVERNANCE}/expression-types` as any);

  if (error || !data) throw new Error("표현 유형을 불러오지 못했습니다.");
  return data as Code[];
}

export async function changeExpressionStatus(
  expressionId: number,
  status: TermStatus,
): Promise<Expression> {
  const path = `${GOVERNANCE}/expressions/${expressionId}/status` as const;
  const { data, error } = await apiClient.POST(path as any, { body: { status } } as any);

  if (error || !data) throw new Error("표현 상태를 변경하지 못했습니다.");
  return data as Expression;
}

export async function changeTermStatus(termId: number, status: TermStatus): Promise<TermDetail> {
  const path = `${GOVERNANCE}/terms/${termId}/status` as const;
  const { data, error } = await apiClient.POST(path as any, { body: { status } } as any);

  if (error || !data) throw new Error("용어 상태를 변경하지 못했습니다.");
  return data as TermDetail;
}
