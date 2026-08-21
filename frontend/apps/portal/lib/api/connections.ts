import { apiClient } from "@/lib/api/client";

// TODO: 백엔드 연동 시 경로를 /api/mock/ 에서 /api/v1/ 로 변경

export const CONNECTION_TYPES = ["postgresql", "oracle", "mysql", "ftp", "s3"] as const;
export type ConnectionType = (typeof CONNECTION_TYPES)[number];

export type ConnectionRow = {
  connection_id: string;
  connection_name: string;
  connection_type: ConnectionType;
  host: string;
  /** 포트를 사용하지 않으면 null */
  port: number | null;
  username: string;
  /** DB: 데이터베이스명, FTP/S3: 시작 경로 */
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
>;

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

export async function deleteConnection(id: string): Promise<void> {
  const path = `/api/mock/data-connector/connections/${id}` as const;
  const { error } = await apiClient.DELETE(path);
  if (error) throw new Error(`Connection 삭제 실패: ${String(error)}`);
}
