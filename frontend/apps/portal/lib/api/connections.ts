import type { components } from "@ardp/api-client";

import { apiClient } from "@/lib/api/client";

/**
 * `ardp-connector` 의 connection API.
 *
 * @remarks
 * 브라우저가 아는 주소는 `ardp-app-api` 하나다 (규칙 4). 커넥터 경로는 게이트웨이의
 * `/api/v1/data-connector/*` 아래에 그대로 있고, 커넥터 주소(`.env` 의
 * `ARDP_CONNECTOR_URL`)는 `ardp-app-api` 만 안다.
 *
 * 경로도 타입도 손으로 쓰지 않는다 — `packages/api-client/schema.d.ts` 는 `make codegen`
 * 이 `openapi.json` 에서 만들고, 여기 있는 것은 화면이 부르는 이름을 붙인 별칭뿐이다.
 * 계약에 없는 경로를 적으면 컴파일이 깨진다.
 *
 * @packageDocumentation
 */

type Schemas = components["schemas"];

/** 서버가 `/connection-types` 로 알려 주는 값. 화면이 목록을 만들지 않는다. */
export type ConnectionType = ConnectionRow["connection_type"];

/** 유형별 입력 폼을 만드는 근거. `config_schema` 는 JSON Schema. */
export type ConnectionTypeInfo = Schemas["DataConnector_ConnectionTypeOut"];

/** 목록 한 행. 비밀번호는 어떤 응답에도 실리지 않는다. */
export type ConnectionRow = Schemas["DataConnector_ConnectionOut"];

/** 등록 본문. 비밀번호는 `config` 가 아니라 `secret` 으로 따로 보낸다. */
export type ConnectionCreate = Schemas["DataConnector_ConnectionCreate"];

/** 수정 본문. 넘긴 필드만 바뀐다 (PATCH). */
export type ConnectionUpdate = Schemas["DataConnector_ConnectionUpdate"];

/** 연결 테스트 결과. `code` 로 분기하고 `detail` 을 그대로 보여준다. */
export type ProbeResult = Schemas["DataConnector_ProbeOut"];

/** 한 쪽. `page` 는 1부터 센다 — 커넥터 계약. */
export type ConnectionPage = Schemas["DataConnector_ConnectionPage"];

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
  try {
    // 빈 값은 `undefined` 로 넘긴다 — client 가 그런 항목을 질의 문자열에서 뺀다.
    const { data, error } = await apiClient.GET("/api/v1/data-connector/connections", {
      params: {
        query: {
          q: filter.q || undefined,
          connection_type: filter.connection_type || undefined,
          status: filter.status || undefined,
          page: filter.page ?? 1,
          size: filter.size,
        },
      },
    });
    if (error) return EMPTY_PAGE;
    return data ?? EMPTY_PAGE;
  } catch {
    return EMPTY_PAGE;
  }
}

/** 유형 목록. 등록 폼의 선택지와 입력 항목이 여기서 온다. */
export async function listConnectionTypes(): Promise<ConnectionTypeInfo[]> {
  try {
    const { data, error } = await apiClient.GET("/api/v1/data-connector/connection-types");
    if (error) return [];
    return data?.types ?? [];
  } catch {
    return [];
  }
}

/** 등록. 쓰기라 실패를 흡수하지 않음. */
export async function createConnection(input: ConnectionCreate): Promise<ConnectionRow> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/connections", {
    body: input,
  });
  if (error || !data) throw new Error(`Connection 등록 실패: ${detailOf(error)}`);
  return data;
}

/** 수정. 넘긴 필드만 바뀐다. */
export async function updateConnection(
  id: number,
  input: ConnectionUpdate,
): Promise<ConnectionRow> {
  const { data, error } = await apiClient.PATCH(
    "/api/v1/data-connector/connections/{connection_id}",
    { params: { path: { connection_id: id } }, body: input },
  );
  if (error || !data) throw new Error(`Connection 수정 실패: ${detailOf(error)}`);
  return data;
}

export async function deleteConnection(id: number): Promise<void> {
  const { error } = await apiClient.DELETE("/api/v1/data-connector/connections/{connection_id}", {
    params: { path: { connection_id: id } },
  });
  if (error) throw new Error(`Connection 삭제 실패: ${detailOf(error)}`);
}

/**
 * 아직 저장하지 않은 접속 정보로 연결 테스트.
 *
 * @remarks
 * 화면에 입력된 값을 그대로 시험한다. 비밀번호를 함께 보내야 하므로 수정 화면에서
 * 비밀번호를 다시 입력하지 않았다면 {@link testSavedConnection} 을 쓴다.
 */
export async function testConnection(
  input: Schemas["DataConnector_ProbeRequest"],
): Promise<ProbeResult> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/connections/test", {
    body: input,
  });
  if (error || !data) throw new Error(`연결 테스트 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 저장된 Connection 을 그대로 연결 테스트.
 *
 * @remarks
 * 저장된 접속 정보와 비밀번호를 서버가 쓴다. 본문은 `{ path }` 뿐이고 config 를 받지
 * 않는다 — 화면에서 고친 값이 아니라 **저장된 값**을 시험한다는 뜻이다.
 */
export async function testSavedConnection(id: number, path?: string): Promise<ProbeResult> {
  const { data, error } = await apiClient.POST(
    "/api/v1/data-connector/connections/{connection_id}/test",
    { params: { path: { connection_id: id } }, body: { path: path ?? null } },
  );
  if (error || !data) throw new Error(`연결 테스트 실패: ${detailOf(error)}`);
  return data;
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
