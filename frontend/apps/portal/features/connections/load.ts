import { apiClient, apiClientWithFallback } from "@/lib/api";

import { connection, connectionCheck, connectionList, type Connection } from "./schema";

// 화면은 API door 만 부른다 (ADR 0004). 컴포넌트의 주소를 브라우저가 알지 않는다.

export async function loadConnections(): Promise<Connection[]> {
  const raw = await apiClientWithFallback<unknown>("/data-connector/connections", []);
  const parsed = connectionList.safeParse(raw);
  return parsed.success ? parsed.data : [];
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
  const raw = await apiClient<unknown>("/data-connector/connections", {
    method: "POST",
    body: JSON.stringify({ ...input, kind: "filesystem" }),
  });
  return connection.parse(raw);
}

/** 등록된 뒤에도 원천은 사라진다. Connection 표의 «연결 오류» 배지가 이것을 쓴다. */
export async function testConnection(id: string) {
  const raw = await apiClient<unknown>(`/data-connector/connections/${id}/test`, { method: "POST" });
  return connectionCheck.parse(raw);
}
