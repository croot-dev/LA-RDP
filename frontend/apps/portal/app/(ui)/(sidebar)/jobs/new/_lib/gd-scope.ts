/**
 * 작업이 의미 분석에서 쓸 지식 그룹 범위.
 *
 * @remarks
 * `parameters.gd_job_ids` 로는 「특정 그룹을 고르는 중인데 아직 하나도 안 고름」을 표현할
 * 수 없다. 빈 배열은 「전체 사용」이라 선택을 모두 풀면 조용히 전체로 바뀌기 때문.
 * 화면은 이 타입으로 들고 있다가 등록할 때만 변환한다.
 */
export type GdScope = { kind: "none" } | { kind: "all" } | { kind: "some"; ids: string[] };

export const DEFAULT_GD_SCOPE: GdScope = { kind: "none" };

/**
 * `parameters.gd_job_ids` 값. 설계 `governance-data-structure.md` §2.2.
 *
 * @returns 미사용은 `undefined`(키 없음), 전체는 `[]`, 특정 그룹은 정렬한 `job_id` 배열
 */
export function gdJobIdsOf(scope: GdScope): string[] | undefined {
  if (scope.kind === "none") return undefined;
  if (scope.kind === "all") return [];
  return [...new Set(scope.ids)].sort();
}

/** 다음 단계로 넘어갈 수 있는가. 특정 그룹은 하나 이상 골라야 한다. */
export function gdScopeComplete(scope: GdScope): boolean {
  return scope.kind !== "some" || scope.ids.length > 0;
}

export function describeGdScope(scope: GdScope): string {
  if (scope.kind === "none") return "미사용";
  if (scope.kind === "all") return "전체 사용 (실행 시점의 사용 가능 그룹)";
  return `${scope.ids.length}개 선택`;
}
