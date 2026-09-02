---
name: data-fetching
description: frontend/apps/portal 에서 백엔드 데이터를 조회하거나 변경하는 화면을 작성하고 수정할 때 사용한다. 목록·상세 조회, 폴링, 등록·수정·삭제, 변경 후 갱신에 적용한다. useState 와 useEffect 로 fetch 결과를 보관하는 코드는 이 규칙 위반이므로 함께 수정한다. 입력값·열림 여부·선택된 탭 같은 화면 내부 상태에는 적용하지 않는다.
---

# 서버 데이터 조회와 변경

## 목표

서버 데이터의 캐시·폴링·로딩 상태·재요청은 React Query 가 전담한다.
화면은 조회 결과를 표시만 한다. 화면이 직접 관리하면 화면마다 방식이 상이해진다.

## 판단 기준

값의 정본 위치에 따라 도구를 선택한다.

| 정본 | 도구 | 예 |
|---|---|---|
| 서버 | React Query | 목록, 상세, 스캔 상태, 조회 결과 |
| 화면 | `useState` | 입력 중인 검색어, 대화상자 열림 여부, 선택된 행의 key |

검색어는 양쪽에 해당한다. 입력값은 `useState`, 그 값으로 조회한 결과는 React Query.

## 작업 순서

1. `lib/api/` 에 호출 함수가 있는지 확인한다. 없으면 먼저 작성한다.
2. `lib/queries/` 에 `queryOptions` 를 선언한다.
3. 화면에서 `useQuery` 로 조회한다.
4. 변경은 `useMutation` 으로 처리하고 성공 시 `invalidateQueries` 로 갱신한다.

## 작성 규칙

### 계층

- 백엔드 호출 함수는 `lib/api/` 에 정의한다. React Query 를 import 하지 않는다.
- `queryOptions` 와 `useMutation` 훅은 `lib/queries/` 에 정의한다.
- 화면은 `lib/queries/` 의 export 만 호출한다. `queryFn` 을 화면에 직접 작성하지 않는다.

```ts
// lib/queries/scans.ts
export function scanItemsQueryOptions(scanId: number, filter: ItemFilter) {
  return queryOptions({
    queryKey: [SCANS, scanId, "items", filter],
    queryFn: () => listScanItems(scanId, filter),
  });
}
```

```tsx
// 화면
const { data, isPending } = useQuery(scanItemsQueryOptions(scanId, filter));
```

### 캐시 키

- 키 문자열은 `lib/queries/` 의 모듈 상수로 선언하고 export 하지 않는다.
- 조회 결과를 좌우하는 값은 전부 키에 포함한다. 필터·페이지·검색어가 해당한다.

화면이 키를 직접 작성하면 무효화 지점이 분산되고, 누락은 목록 미갱신으로만 노출된다.
키가 조건을 누락하면 서로 다른 조건이 동일한 캐시를 참조한다.

### 수동 구현 금지

React Query 가 제공하는 기능을 다시 구현하지 않는다. `수동 구현` 을 발견하면 `대체` 로 교체한다.

| 수동 구현 | 대체 |
|---|---|
| `useEffect` + `setTimeout` 폴링 | `refetchInterval` |
| `useState` 로 로딩 여부 관리 | `isPending` · `isFetching` |
| `useState` 로 오류 보관 | `isError` · `error` |
| 조건 만족 시에만 조회하는 `if` | `enabled` |
| 페이지 이동 시 이전 값 보관 | `placeholderData` |
| 변경 후 목록을 다시 부르는 호출 | `invalidateQueries` |
| 최신 값 참조용 `useRef` 미러 | 불필요 |

`useRef` 미러는 수동 폴링에서만 필요하다. `useEffect` 의존성으로 인한 재실행을 회피할
목적으로 추가되므로, 폴링을 `refetchInterval` 로 이전하면 함께 제거된다.

### 폴링

- 주기는 `refetchInterval` 로 지정한다.
- 함수형으로 지정하고 갱신 대상이 없으면 `false` 를 반환한다.

종료된 대상까지 계속 조회하면 탭이 열려 있는 동안 요청이 무한히 누적된다.

```ts
refetchInterval: (query) => (query.state.data?.some(isRunning) ? 5_000 : false),
```

### 변경

- 변경은 `useMutation` 으로 처리하고 훅은 `lib/queries/` 에 정의한다.
- 성공 시 관련 키를 `invalidateQueries` 로 무효화한다.
- 낙관적 업데이트는 롤백을 구현할 때만 적용한다.

롤백은 `onMutate` 에서 이전 값을 보관하고 `onError` 에서 복구한다. 롤백 없이 적용하면
실패 시 화면이 서버와 다른 값을 유지한다.

### 오류

- `lib/api/` 의 함수는 예외를 발생시키고 React Query 가 `isError` 로 수신한다.
- 사용자에게 알릴 실패는 토스트로 표시한다.

`lib/api/client.ts` 가 `API_ERROR_EVENT` 를 이미 발생시키므로 중복 표시를 확인한다.

## 예외

React Query 없이 처리 가능한 경우는 다음뿐이다.

- 캐시가 불필요한 일회성 호출. 연결 테스트, 파일 내려받기가 해당한다.
- 서버 컴포넌트에서 직접 `await` 하는 조회.

화면의 단순함은 예외 사유가 아니다. 단순한 화면에도 이후 폴링이 추가된다.

## 검증 및 보고

1. `pnpm lint` · `pnpm typecheck` · `pnpm test` 를 실행한다.
2. 잔여 `useEffect` 가 서버 데이터를 처리하지 않는지 확인한다.
3. 보고에는 이관한 쿼리, 제거한 수동 코드, 검증 결과를 기재한다.
