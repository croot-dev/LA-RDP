import type { components, paths } from "@ardp/api-client";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * `ardp-connector` 의 connection API.
 *
 * @remarks
 * 브라우저가 아는 주소는 `ardp-app-api` 하나다 (규칙 4). 커넥터 경로는 게이트웨이의
 * `/api/v1/data-connector/*` 아래에 그대로 있고, 커넥터 주소(`.env` 의
 * `ARDP_CONNECTOR_URL`)는 `ardp-app-api` 만 안다.
 *
 * 경로도 타입도 손으로 작성 불가. `packages/api-client/schema.d.ts` 는 `pnpm codegen`
 * 이 컴포넌트 OpenAPI 에서 생성하고, 여기 있는 것은 화면이 부르는 이름을 붙인 별칭뿐.
 * 계약에 없는 경로는 컴파일 실패.
 *
 * 같은 커넥터의 scan API 는 `./scans` 참고.
 *
 * @packageDocumentation
 */

type Schemas = components["schemas"];

/** 서버가 `/connection-types` 로 알려 주는 값. 화면에서 목록 생성 불가. */
export type ConnectionType = ConnectionRow["connection_type"];

/** Connection의 용도. 생성·연결 테스트 시 서버에 함께 전달한다. */
export type ConnectionDirection = ConnectionRow["direction_type"];

/** 목록 필터는 생성된 계약을 따른다. Source와 Destination도 여기서 구분한다. */
export type ConnectionFilter = NonNullable<
  paths["/api/v1/data-connector/connections"]["get"]["parameters"]["query"]
>;

/** 유형별 입력 폼을 만드는 근거. `config_schema` 는 JSON Schema. */
export type ConnectionTypeInfo = Schemas["DataConnector_ConnectionTypeOut"];

/** 목록 한 행. 비밀번호는 어떤 응답에도 미포함. */
export type ConnectionRow = Schemas["DataConnector_ConnectionOut"];

/** 등록 본문. 비밀번호는 `config` 가 아니라 `secret` 으로 별도 전달. */
export type ConnectionCreate = Schemas["DataConnector_ConnectionCreate"];

/** 수정 본문. 전달한 필드만 반영 (PATCH). */
export type ConnectionUpdate = Schemas["DataConnector_ConnectionUpdate"];

/** 연결 테스트 결과. `code` 로 분기하고 `detail` 은 그대로 표시. */
export type ProbeResult = Schemas["DataConnector_ProbeOut"];

/** 저장 전 연결 테스트 본문. `direction_type`에 맞는 접근 권한을 확인한다. */
export type ConnectionProbe = Schemas["DataConnector_ProbeRequest"];

/** 목록 한 페이지. `page` 는 1부터 시작. 커넥터 계약. */
export type ConnectionPage = Schemas["DataConnector_ConnectionPage"];

/** 유형별 선택 목록의 한 칸. `value` 를 `config` 에 저장한다. */
export type ConnectionOption = Schemas["DataConnector_OptionOut"];

const EMPTY_PAGE: ConnectionPage = { items: [], page: 1, size: 0, total: 0, total_pages: 1 };

/**
 * Connection 목록 한 페이지.
 *
 * @remarks
 * 읽기 화면이라 실패 시 빈 목록 반환 (ADR 0011 §4).
 *
 * @param filter - 검색어·유형·용도·상태·페이지 번호(1부터)·페이지당 행 수
 */
export async function listConnections(filter: ConnectionFilter): Promise<ConnectionPage> {
  try {
    // 빈 값은 `undefined` 로 전달. client 가 그런 항목을 질의 문자열에서 제외한다.
    const { data, error } = await apiClient.GET("/api/v1/data-connector/connections", {
      params: {
        query: {
          q: filter.q || undefined,
          connection_type: filter.connection_type || undefined,
          direction_type: filter.direction_type || undefined,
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

/** 등록. 서버가 지정한 방향의 접속과 권한을 확인하며 실패 시 예외. */
export async function createConnection(input: ConnectionCreate): Promise<ConnectionRow> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/connections", {
    body: input,
  });
  if (error || !data) throw new Error(`Connection 등록 실패: ${detailOf(error)}`);
  return data;
}

/** 수정. 전달한 필드만 반영. */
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

/** 삭제. */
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
 * 화면에 입력된 값을 그대로 검증. 비밀번호를 함께 보내야 하므로 수정 화면에서
 * 비밀번호를 재입력하지 않았다면 {@link testSavedConnection} 을 사용.
 */
export async function testConnection(input: ConnectionProbe): Promise<ProbeResult> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/connections/test", {
    body: input,
  });
  if (error || !data) throw new Error(`연결 테스트 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 유형별 선택 목록.
 *
 * @remarks
 * 아직 저장하지 않은 접속 정보를 그대로 보내 원천에 직접 묻는다. 비밀번호를 본문으로
 * 받아야 하므로 POST. 앞 단계에서 고른 값을 `config` 에 담으면 그 값에 맞춘 목록이
 * 돌아온다 — Jira 의 상태 목록은 `config.project` 가 있으면 그 프로젝트의 상태만 반환.
 *
 * 연결 테스트와 달리 실패는 200 이 아니라 422 다. 목록을 받지 못한 것은 결과가 아니라
 * 실패이기 때문.
 *
 * @param connectionType - 커넥션 유형. `/connection-types` 가 알려 주는 값
 * @param fieldName - 선택지를 받을 필드. 그 유형의 `config_schema.properties` 에 있는 이름
 * @param input - 원천에 물을 접속 정보와 앞 단계에서 고른 값
 */
export async function listConnectionOptions(
  connectionType: string,
  fieldName: string,
  input: { config?: Record<string, unknown>; secret?: string },
): Promise<ConnectionOption[]> {
  const { data, error } = await apiClient.POST(
    "/api/v1/data-connector/connections/options/{connection_type}/{field_name}",
    {
      params: { path: { connection_type: connectionType, field_name: fieldName } },
      body: input,
    },
  );
  if (error || !data) throw new Error(`선택 목록 조회 실패: ${detailOf(error)}`);
  return data.options;
}

/**
 * 저장된 Connection 을 그대로 연결 테스트.
 *
 * @remarks
 * 저장된 접속 정보와 비밀번호를 서버가 사용. 본문은 `{ path }` 뿐이고 config 미수신.
 * 화면에서 수정한 값이 아니라 저장된 값을 검증한다는 뜻.
 */
export async function testSavedConnection(id: number, path?: string): Promise<ProbeResult> {
  const { data, error } = await apiClient.POST(
    "/api/v1/data-connector/connections/{connection_id}/test",
    { params: { path: { connection_id: id } }, body: { path: path ?? null } },
  );
  if (error || !data) throw new Error(`연결 테스트 실패: ${detailOf(error)}`);
  return data;
}
