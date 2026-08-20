import { apiClient } from "@/lib/api/client";

import { connection, connectionCheck, connectionList, type Connection } from "./connections.schema";

// 화면은 API door 만 부른다 (ADR 0004). 컴포넌트의 주소를 브라우저가 알지 않는다.

export async function loadConnections(): Promise<Connection[]> {
  try {
    const { data, error } = await apiClient.GET("/api/v1/data-connector/connections");
    if (error) return [];
    const parsed = connectionList.safeParse(data);
    return parsed.success ? parsed.data : [];
  } catch {
    return [];
  }
}

/**
 * 원천을 등록한다.
 *
 * 실패를 «삼키지 않는다» — 등록 모달은 「왜 안 되는지」를 보여줘야 한다.
 * door 는 허용 루트 밖·없는 경로를 400 으로 돌려주고, 그 detail 이 사유다.
 */
export async function registerConnection(input: {
  name: string;
  root_path: string;
}): Promise<Connection> {
  const { data, error } = await apiClient.POST("/api/mock/data-connector/connections", {
    body: { ...input, kind: "filesystem" },
  });
  if (error) throw new Error(`Connection 등록 실패: ${String(error)}`);
  return connection.parse(data);
}

/** 등록된 뒤에도 원천은 사라진다. Connection 표의 «연결 오류» 배지가 이것을 쓴다. */
export async function testConnection(id: string) {
  const path = `/api/mock/data-connector/connections/${id}/test` as const;
  const { data, error } = await apiClient.POST(path);
  if (error) throw new Error(`Connection 확인 실패: ${String(error)}`);
  return connectionCheck.parse(data);
}
