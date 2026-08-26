import { apiClient } from "@/lib/api/client";

/**
 * `ardp-connector` 의 connection API.
 *
 * @remarks
 * 브라우저는 같은 오리진의 `/api/connector/*` 를 부르고 Next 가 커넥터로 넘긴다
 * (`next.config.mjs` 의 rewrites). 커넥터 주소는 `.env` 의 `ARDP_CONNECTOR_URL` 한 줄이다.
 *
 * @packageDocumentation
 */

/** 같은 오리진 접두사. Next rewrite 가 이 경로를 커넥터로 넘긴다 (`next.config.mjs`). */
const BASE = "/api/connector" as const;

/** 서버가 `/connection-types` 로 알려 주는 값. 화면이 목록을 만들지 않는다. */
export type ConnectionType = string;

/** 유형별 입력 폼을 만드는 근거. `config_schema` 는 JSON Schema. */
export type ConnectionTypeInfo = {
  connection_type: ConnectionType;
  label: string;
  config_schema: {
    properties?: Record<string, { type?: string; default?: unknown; description?: string }>;
    required?: string[];
  };
};

/** 목록 한 행. 커넥터의 `ConnectionOut` 과 같다. */
export type ConnectionRow = {
  connection_id: number;
  name: string;
  connection_type: ConnectionType;
  /** 유형마다 모양이 다르다. 화면은 유형을 보고 해석한다 */
  config: Record<string, unknown>;
  description: string;
  status: string;
  /** 목록 표기용으로 서버가 만들어 준 문자열 */
  info_primary: string;
  info_secondary: string;
  last_tested_at: string | null;
  last_latency_ms: number | null;
  last_error: string | null;
  created_at: string;
  updated_at: string;
};

/** 등록 본문. 비밀번호는 `config` 가 아니라 `secret` 으로 따로 보낸다. */
export type ConnectionCreate = {
  name: string;
  connection_type: ConnectionType;
  config: Record<string, unknown>;
  secret?: string;
  description?: string;
};

/** 수정 본문. 넘긴 필드만 바뀐다 (PATCH). */
export type ConnectionUpdate = {
  name?: string;
  config?: Record<string, unknown>;
  secret?: string;
  description?: string;
};

/** 연결 테스트 결과. `code` 로 분기하고 `detail` 을 그대로 보여준다. */
export type ProbeResult = {
  connected: boolean;
  code: string;
  detail?: string;
  latency_ms?: number | null;
};

export type ConnectionPage = {
  items: ConnectionRow[];
  /** 1부터 센다 — 커넥터 계약 */
  page: number;
  size: number;
  total: number;
  total_pages: number;
};

const EMPTY_PAGE: ConnectionPage = { items: [], page: 1, size: 0, total: 0, total_pages: 1 };

/**
 * Connection 한 쪽 조회.
 *
 * @remarks
 * 읽기 화면이라 실패를 빈 목록으로 흡수 (ADR 0011 §4).
 *
 * @param filter - 검색어·유형·상태·쪽 번호(**1부터**)·쪽당 행 수
 */
export async function listConnections(filter: {
  q?: string;
  connection_type?: string;
  status?: string;
  page?: number;
  size?: number;
}): Promise<ConnectionPage> {
  const query = new URLSearchParams();
  if (filter.q) query.set("q", filter.q);
  if (filter.connection_type) query.set("connection_type", filter.connection_type);
  if (filter.status) query.set("status", filter.status);
  query.set("page", String(filter.page ?? 1));
  if (filter.size) query.set("size", String(filter.size));

  try {
    const path = `${BASE}/connections?${query.toString()}` as const;
    const { data, error } = await apiClient.GET(path);
    if (error) return EMPTY_PAGE;
    const payload = data as Partial<ConnectionPage> | undefined;
    return {
      items: payload?.items ?? [],
      page: payload?.page ?? 1,
      size: payload?.size ?? 0,
      total: payload?.total ?? 0,
      total_pages: payload?.total_pages ?? 1,
    };
  } catch {
    return EMPTY_PAGE;
  }
}

/** 유형 목록. 등록 폼의 선택지와 입력 항목이 여기서 온다. */
export async function listConnectionTypes(): Promise<ConnectionTypeInfo[]> {
  try {
    const path = `${BASE}/connection-types` as const;
    const { data, error } = await apiClient.GET(path);
    if (error) return [];
    return (data as { types?: ConnectionTypeInfo[] } | undefined)?.types ?? [];
  } catch {
    return [];
  }
}

/** 등록. 쓰기라 실패를 흡수하지 않음. */
export async function createConnection(input: ConnectionCreate): Promise<ConnectionRow> {
  const path = `${BASE}/connections` as const;
  const { data, error } = await apiClient.POST(path, { body: input });
  if (error) throw new Error(`Connection 등록 실패: ${detailOf(error)}`);
  return data as ConnectionRow;
}

/** 수정. 넘긴 필드만 바뀐다. */
export async function updateConnection(
  id: number,
  input: ConnectionUpdate,
): Promise<ConnectionRow> {
  const path = `${BASE}/connections/${id}` as const;
  const { data, error } = await apiClient.PATCH(path, { body: input });
  if (error) throw new Error(`Connection 수정 실패: ${detailOf(error)}`);
  return data as ConnectionRow;
}

export async function deleteConnection(id: number): Promise<void> {
  const path = `${BASE}/connections/${id}` as const;
  const { error } = await apiClient.DELETE(path);
  if (error) throw new Error(`Connection 삭제 실패: ${detailOf(error)}`);
}

/**
 * 아직 저장하지 않은 접속 정보로 연결 테스트.
 *
 * @remarks
 * 화면에 입력된 값을 그대로 시험한다. 비밀번호를 함께 보내야 하므로 수정 화면에서
 * 비밀번호를 다시 입력하지 않았다면 {@link testSavedConnection} 을 쓴다.
 */
export async function testConnection(input: {
  connection_type: string;
  config: Record<string, unknown>;
  secret?: string;
}): Promise<ProbeResult> {
  const path = `${BASE}/connections/test` as const;
  const { data, error } = await apiClient.POST(path, { body: input });
  if (error) throw new Error(`연결 테스트 실패: ${detailOf(error)}`);
  return data as ProbeResult;
}

/**
 * 저장된 Connection 을 그대로 연결 테스트.
 *
 * @remarks
 * 저장된 접속 정보와 비밀번호를 서버가 쓴다. 본문은 `{ path }` 뿐이고 config 를 받지
 * 않는다 — 화면에서 고친 값이 아니라 **저장된 값**을 시험한다는 뜻이다.
 */
export async function testSavedConnection(id: number, path?: string): Promise<ProbeResult> {
  const url = `${BASE}/connections/${id}/test` as `${typeof BASE}/connections/test`;
  const { data, error } = await apiClient.POST(url, { body: { path: path ?? null } });
  if (error) throw new Error(`연결 테스트 실패: ${detailOf(error)}`);
  return data as ProbeResult;
}

/** FastAPI 의 `{"detail": …}` 를 사람이 읽을 문구로. */
function detailOf(error: unknown): string {
  if (typeof error === "object" && error !== null && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    return JSON.stringify(detail);
  }
  return String(error);
}
