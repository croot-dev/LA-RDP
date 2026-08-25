import { apiClient } from "@/lib/api/client";

// TODO: 백엔드 연동 시 경로를 /api/mock/ 에서 /api/v1/ 로 변경

export const CONNECTION_TYPES = ["postgresql", "ftp"] as const;
export type ConnectionType = (typeof CONNECTION_TYPES)[number];

export type ConnectionRow = {
  connection_id: string;
  connection_name: string;
  connection_type: ConnectionType;
  host: string;
  /** 포트를 사용하지 않으면 null */
  port: number | null;
  username: string;
  /** DB: 데이터베이스명, FTP: 시작 경로 */
  default_path: string;
  /** 유형별 접속 옵션 */
  config: Record<string, unknown>;
  status: "unchecked" | "ok" | "error";
  status_message: string;
  /** 미확인 시 빈 문자열 */
  checked_at: string;
  created_at: string;
  updated_at: string;
};

/** 수정 가능한 필드. status 계열과 시각은 서버가 관리한다. */
export type ConnectionInput = Pick<
  ConnectionRow,
  "connection_name" | "connection_type" | "host" | "port" | "username" | "default_path" | "config"
> & {
  /** 수정에서 비워 보내면 기존 비밀번호를 유지한다. */
  password?: string;
};

export type ConnectionTestResult = { ok: boolean; message: string };

export async function listConnections(filter: {
  q?: string;
  type?: string;
}): Promise<ConnectionRow[]> {
  try {
    const { data, error } = await apiClient.GET("/api/mock/data-connector/connections", {
      params: { query: { q: filter.q ?? "", type: filter.type ?? "" } },
    });
    if (error) return [];
    return (data as { items?: ConnectionRow[] } | undefined)?.items ?? [];
  } catch {
    return [];
  }
}

export async function updateConnection(id: string, input: ConnectionInput): Promise<ConnectionRow> {
  const path = `/api/mock/data-connector/connections/${id}` as const;
  const { data, error } = await apiClient.PUT(path, { body: input });
  if (error) throw new Error(`Connection 수정 실패: ${String(error)}`);
  return data as ConnectionRow;
}

export async function createConnection(input: ConnectionInput): Promise<ConnectionRow> {
  const { data, error } = await apiClient.POST("/api/mock/data-connector/connections", {
    body: input,
  });
  if (error) throw new Error(`Connection 등록 실패: ${String(error)}`);
  return data as ConnectionRow;
}

/** 저장 전 입력값으로 접속 가능 여부를 확인한다. */
export async function testConnection(
  input: ConnectionInput,
  connectionId?: string,
): Promise<ConnectionTestResult> {
  const { data, error } = await apiClient.POST("/api/mock/data-connector/connections/test", {
    body: { ...input, connection_id: connectionId },
  });
  if (error) throw new Error(`연결 테스트 실패: ${String(error)}`);
  return data as ConnectionTestResult;
}

export async function deleteConnection(id: string): Promise<void> {
  const path = `/api/mock/data-connector/connections/${id}` as const;
  const { error } = await apiClient.DELETE(path);
  if (error) throw new Error(`Connection 삭제 실패: ${String(error)}`);
}
