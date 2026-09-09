import { keepPreviousData, queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  createConnection,
  deleteConnection,
  listConnections,
  updateConnection,
  type ConnectionUpdate,
} from "@/lib/api/connections";

/**
 * Connection 캐시 키. 키를 아는 유일한 자리.
 *
 * @remarks
 * 화면이 키를 직접 사용하면 무효화 지점이 분산되고, 누락 시 목록 미갱신으로만 노출.
 */
const CONNECTIONS = "connections";

/** 목록 조회 조건. 쪽 번호는 **1부터**. */
export interface ConnectionFilter {
  q?: string;
  connection_type?: string;
  status?: string;
  page?: number;
  size?: number;
}

/**
 * Connection 목록 한 쪽.
 *
 * @remarks
 * 쪽을 옮기는 동안 이전 쪽을 유지해 표가 비었다 다시 차는 깜빡임 방지.
 */
export function connectionsQueryOptions(filter: ConnectionFilter) {
  return queryOptions({
    queryKey: [CONNECTIONS, "list", filter],
    queryFn: () => listConnections(filter),
    placeholderData: keepPreviousData,
  });
}

/**
 * Connection 등록.
 *
 * @remarks
 * 조건별로 캐시가 갈리므로 목록 전체를 무효화한다. 등록된 행이 어느 쪽에 들어갈지
 * 화면이 알 수 없다.
 */
export function useCreateConnection() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: createConnection,
    onSuccess: () => client.invalidateQueries({ queryKey: [CONNECTIONS] }),
  });
}

export function useUpdateConnection() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: ConnectionUpdate }) =>
      updateConnection(id, input),
    onSuccess: () => client.invalidateQueries({ queryKey: [CONNECTIONS] }),
  });
}

export function useDeleteConnection() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: deleteConnection,
    onSuccess: () => client.invalidateQueries({ queryKey: [CONNECTIONS] }),
  });
}
