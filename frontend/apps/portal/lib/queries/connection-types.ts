import { queryOptions, useQuery } from "@tanstack/react-query";

import { listConnectionTypes } from "@/lib/api/connections";

export const connectionTypesQueryOptions = queryOptions({
  queryKey: ["connection-types"],
  queryFn: listConnectionTypes,
  staleTime: Infinity,
});

/**
 * 유형 코드를 표시 이름으로 옮기는 함수.
 *
 * @remarks
 * 유형 목록의 정본은 커넥터의 `/connection-types` 다. 목록에 없는 코드는 그대로
 * 표시한다 — 커넥터가 유형을 늘렸는데 화면이 아직 모르는 상태에서 빈 칸을 내놓지
 * 않기 위함.
 *
 * @returns 코드를 받아 라벨을 돌려주는 함수. 목록이 도착하기 전에는 코드를 그대로 반환
 *
 * @example
 * ```tsx
 * const labelOfType = useConnectionTypeLabel();
 * <Badge>{labelOfType(row.connection_type)}</Badge>
 * ```
 */
export function useConnectionTypeLabel(): (type: string) => string {
  const { data: types = [] } = useQuery(connectionTypesQueryOptions);
  return (type) => types.find((info) => info.connection_type === type)?.label ?? type;
}
