/* eslint-disable @typescript-eslint/no-explicit-any */

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * `ardp-governance` 의 표준용어 API.
 *
 * @remarks
 * `ardp-app-api` 가 governance 를 `{rest}` 로 중계해 응답 타입이 계약에 미포함. 그래서
 * 이 파일만 타입을 직접 선언하고 경로를 `as any` 로 전달한다. `ardp-app-api` 가 응답
 * 모델을 선언하면 `apiClient` 의 생성 타입으로 교체하고 단언을 전부 제거 필요.
 *
 * @packageDocumentation
 */

/** 용어·표현의 상태. `ardp-governance` 의 `*_status_known` CHECK 와 같은 값. */
export type TermStatus = "CANDIDATE" | "ACTIVE" | "INACTIVE" | "REJECTED";

/** 용어·표현의 출처. `gov_origin` 코드표와 같은 값. */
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
  /** 검색어에 걸린 표현. `q` 로 조회했을 때만 포함. */
  matched_expressions: string[];
}

export interface TermDetail extends Term {
  expressions: Expression[];
  /** 최근 검토 정보. 검토 전이거나 이전 버전 응답에서는 누락 가능. */
  review_comment?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
}

export interface TermPage {
  domain_cds?: string[];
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
  /** 최상위는 null. code와 같은 참조 코드 형식(예: IND-A). */
  parent_cd: string | null;
}

export interface TermListParams {
  q?: string;
  /** 해당 도메인과 하위 분류에 속한 용어를 조회. 생략하면 전체. */
  domain_cd?: string;
  /** 반복 query parameter 로 전달. 미지정 시 상태 무필터. */
  status?: TermStatus[];
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  size?: number;
}

/** 게이트웨이의 governance 중계 접두사. */
const GOVERNANCE = "/api/v1/governance";

export interface TermChange {
  change_id: number;
  table_nm: string;
  row_pk: string;
  action: "INSERT" | "UPDATE" | "DELETE";
  changed_columns: string[] | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  changed_by: string;
  changed_at: string;
}

export interface TermHistoryPage {
  items: TermChange[];
  total: number;
  page: number;
  size: number;
  total_pages: number;
}

export async function getTermHistory(
  termId: number,
  page = 1,
  expressionId?: number,
): Promise<TermHistoryPage> {
  const { data, error, response } = await apiClient.GET(
    `${GOVERNANCE}/terms/${termId}/history` as any,
    { params: { query: { page, size: 20, expression_id: expressionId } } } as any,
  );
  if (!response.ok || !data) throw new Error(`변경 이력 조회 실패: ${detailOf(error)}`);
  return data as TermHistoryPage;
}

export interface TermCreate {
  domain_cd: string;
  term_nm: string;
  description: string;
}

export type TermUpdate = Pick<TermCreate, "term_nm" | "description">;

/** 기본정보 수정. 전달한 필드만 반영. */
export async function updateTerm(termId: number, input: TermUpdate): Promise<TermDetail> {
  const { data, error, response } = await apiClient.PATCH(
    `${GOVERNANCE}/terms/${termId}` as any,
    { body: { term_nm: input.term_nm, description: input.description } } as any,
  );
  if (!response.ok || !data) throw new Error(`기본정보 수정 실패: ${detailOf(error)}`);
  return data as TermDetail;
}

export interface ExpressionCreate {
  expression: string;
  expression_type: string;
  status?: Exclude<TermStatus, "CANDIDATE">;
}

/** 용어에 변형표현 추가. */
export async function createExpression(
  termId: number,
  input: ExpressionCreate,
): Promise<Expression> {
  const { data, error, response } = await apiClient.POST(
    `${GOVERNANCE}/terms/${termId}/expressions` as any,
    { body: input } as any,
  );
  if (!response.ok || !data) throw new Error(`표현 추가 실패: ${detailOf(error)}`);
  return data as Expression;
}

/** 용어 등록. `origin=LEGACY` · `status=ACTIVE` 로 생성. */
export async function createTerm(input: TermCreate): Promise<TermDetail> {
  const { data, error, response } = await apiClient.POST(
    `${GOVERNANCE}/terms` as any,
    { body: input } as any,
  );
  if (!response.ok || !data) throw new Error(`용어 등록 실패: ${detailOf(error)}`);
  return data as TermDetail;
}

/** 용어 삭제. 딸린 변형표현도 함께 삭제. */
export async function deleteTerm(termId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE(`${GOVERNANCE}/terms/${termId}` as any);
  if (!response.ok) throw new Error(`용어 삭제 실패: ${detailOf(error)}`);
}

/** 변형표현 삭제. */
export async function deleteExpression(expressionId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE(
    `${GOVERNANCE}/expressions/${expressionId}` as any,
  );
  if (!response.ok) throw new Error(`표현 삭제 실패: ${detailOf(error)}`);
}

/**
 * 표준용어 목록 한 페이지.
 *
 * @param params - `page` 는 1부터 시작. 빈 문자열인 항목은 질의에서 제외
 */
export async function listTerms(params: TermListParams): Promise<TermPage> {
  const query = new URLSearchParams();
  for (const [key, raw] of Object.entries(params)) {
    if (Array.isArray(raw)) for (const value of raw) query.append(key, value);
    else if (raw !== undefined && raw !== "") query.set(key, String(raw));
  }
  const path = `${GOVERNANCE}/terms?${query.toString()}` as const;
  const { data, error } = await apiClient.GET(path as any);

  if (error || !data) throw new Error(`표준용어 목록 조회 실패: ${detailOf(error)}`);
  return data as TermPage;
}

/** 용어 한 건의 상세. 변형표현 목록과 최근 검토 정보 포함. */
export async function getTerm(termId: number): Promise<TermDetail> {
  const path = `${GOVERNANCE}/terms/${termId}` as const;
  const { data, error } = await apiClient.GET(path as any);

  if (error || !data) throw new Error(`표준용어 상세 조회 실패: ${detailOf(error)}`);
  return data as TermDetail;
}

/** Domain 코드 목록. 등록 폼의 선택지가 여기서 온다. */
export async function listDomains(): Promise<Domain[]> {
  const { data, error } = await apiClient.GET(`${GOVERNANCE}/domains` as any);

  if (error || !data) throw new Error(`Domain 목록 조회 실패: ${detailOf(error)}`);
  return data as Domain[];
}

/** 변형표현의 유형 코드 목록. */
export async function listExpressionTypes(): Promise<Code[]> {
  const { data, error } = await apiClient.GET(`${GOVERNANCE}/expression-types` as any);

  if (error || !data) throw new Error(`표현 유형 조회 실패: ${detailOf(error)}`);
  return data as Code[];
}

/** 변형표현의 상태 변경. 검토 결과의 반영 경로. */
export async function changeExpressionStatus(
  expressionId: number,
  status: TermStatus,
): Promise<Expression> {
  const path = `${GOVERNANCE}/expressions/${expressionId}/status` as const;
  const { data, error } = await apiClient.POST(path as any, { body: { status } } as any);

  if (error || !data) throw new Error(`표현 상태 변경 실패: ${detailOf(error)}`);
  return data as Expression;
}

/** 용어의 상태 변경. 검토 결과의 반영 경로. */
export async function changeTermStatus(termId: number, status: TermStatus): Promise<TermDetail> {
  const path = `${GOVERNANCE}/terms/${termId}/status` as const;
  const { data, error } = await apiClient.POST(path as any, { body: { status } } as any);

  if (error || !data) throw new Error(`용어 상태 변경 실패: ${detailOf(error)}`);
  return data as TermDetail;
}
