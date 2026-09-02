import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import {
  cancelScan,
  listScanItems,
  listScans,
  rerunScan,
  startScan,
  updateSelection,
  type Scan,
  type ScanCreate,
  type SelectionUpdate,
} from "@/lib/api/scans";

/**
 * 스캔 캐시 키. 키를 아는 유일한 자리.
 *
 * @remarks
 * 화면이 키를 직접 사용하면 무효화 지점이 분산되고, 누락 시 목록 미갱신으로만 노출.
 */
const SCANS = "scans";

/** 스캔 상태 폴링 주기. */
const POLL_MS = 5_000;

/** 아직 종료되지 않은 스캔 여부. 재조회 대상 판별용. */
export function isScanLive(scan: Scan): boolean {
  const status = scan.status.toLowerCase();
  return (
    status !== "done" && status !== "failed" && status !== "cancelled" && status !== "canceled"
  );
}

/**
 * 보유한 스캔들의 상태.
 *
 * @remarks
 * `scan_id` 를 일괄 조회. Source 마다 쿼리를 두지 않는다. 타 사용자 스캔 혼입은
 * 화면이 보유한 id 로만 조회해 방지.
 *
 * @param scanIds - 화면이 보유한 `scan_id`
 */
export function scansQueryOptions(scanIds: number[]) {
  return queryOptions({
    queryKey: [SCANS, "status", [...scanIds].sort((a, b) => a - b)],
    queryFn: () => listScans(scanIds),
    enabled: scanIds.length > 0,
    // 도는 스캔이 없으면 값이 변할 일이 없어 폴링 중단.
    refetchInterval: (query) => (query.state.data?.some(isScanLive) ? POLL_MS : (false as const)),
  });
}

/** 스캔 항목 조회 조건. `page` 는 1부터 — 커넥터 계약. */
export type ItemFilter = { q: string; page: number; size: number };

/**
 * 스캔이 찾은 항목 한 쪽.
 *
 * @remarks
 * `is_selected` 의 정본이 서버라 선택 변경도 이 캐시의 무효화로 반영.
 *
 * @param scanId - 대상 스캔. `undefined` 면 조회하지 않는다
 */
export function scanItemsQueryOptions(scanId: number | undefined, filter: ItemFilter) {
  return queryOptions({
    queryKey: [SCANS, scanId, "items", filter],
    queryFn: () => listScanItems(scanId!, filter),
    enabled: scanId !== undefined,
    // 같은 Scan의 페이지·검색 전환에서만 옛 목록을 유지한다. Source가 바뀌었는데 이전
    // 파일을 보여주면 그 item_id를 새 Scan의 선택 변경 요청에 보낼 수 있다.
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === scanId ? previous : undefined,
  });
}

/** 스캔 접수. 결과는 {@link scansQueryOptions} 폴링으로 확인. */
export function useStartScan() {
  return useMutation({ mutationFn: (input: ScanCreate) => startScan(input) });
}

/**
 * 스캔 취소.
 *
 * @remarks
 * 이미 종료된 스캔이면 `cancelled: false` 와 그 시점 상태를 반환. 어느 쪽이든 상태와
 * 항목이 변경되므로 스캔 키 전체를 무효화한다.
 */
export function useCancelScan() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (scanId: number) => cancelScan(scanId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [SCANS] }),
  });
}

/**
 * 동일 조건으로 재스캔.
 *
 * @remarks
 * 새 `scan_id` 를 반환하므로 호출부가 그 값을 Source 에 반영해야 한다.
 */
export function useRerunScan() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (scanId: number) => rerunScan(scanId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [SCANS] }),
  });
}

/**
 * 항목 선택 변경.
 *
 * @remarks
 * 낙관적 업데이트 미적용. `all` 로 필터 전체를 변경하면 서버의 집계 대상과 화면이
 * 보유한 쪽이 달라 복구할 이전 값을 특정 불가. 성공 후 무효화로 반영.
 */
export function useUpdateSelection(scanId: number | undefined) {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: (input: SelectionUpdate) => updateSelection(scanId!, input),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [SCANS, scanId, "items"] }),
  });
}
