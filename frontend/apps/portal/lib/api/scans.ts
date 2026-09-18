import type { components } from "@ardp/api-client";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * `ardp-connector` 의 scan API. connection API 는 `./connections` 참고.
 *
 * @packageDocumentation
 */

type Schemas = components["schemas"];

/** 스캔 한 건의 진행 상태와 집계. */
export type Scan = Schemas["DataConnector_ScanOut"];

/** 스캔 요청. `source_path` 는 수집 시작 위치. */
export type ScanCreate = Schemas["DataConnector_ScanCreate"];

/** 스캔이 찾아낸 항목 하나. 파일 또는 테이블. */
export type ScanItem = Schemas["DataConnector_ScanItemOut"];

/** 항목 목록 한 페이지. `selected_count` 는 페이지가 아니라 스캔 전체 기준. */
export type ScanItemPage = Schemas["DataConnector_ScanItemPage"];

/** 선택 변경 요청. `item_ids` 는 해당 항목만, `all` 은 필터에 걸린 전체. */
export type SelectionUpdate = Schemas["DataConnector_SelectionUpdate"];

/** 선택 변경 결과. */
export type SelectionResult = Schemas["DataConnector_SelectionResult"];

const EMPTY_ITEMS: ScanItemPage = {
  items: [],
  page: 1,
  size: 0,
  total: 0,
  total_pages: 1,
  selected_count: 0,
};

/** 등록 확인에 사용할 스캔 전체 선택 수. 조회 실패 시 0건으로 대체 불가. */
export async function getScanSelectedCount(scanId: number): Promise<number> {
  const { data, error } = await apiClient.GET("/api/v1/data-connector/scans/{scan_id}/items", {
    params: { path: { scan_id: scanId }, query: { page: 1, size: 1, include_archives: false } },
  });
  if (error || !data) throw new Error("선택한 파일 수를 불러오지 못했습니다. 다시 시도해 주세요.");
  return data.selected_count;
}

/** 스캔 요청. 결과는 폴링으로 확인. */
export async function startScan(input: ScanCreate): Promise<Scan> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/scans", { body: input });
  if (error || !data) throw new Error(`스캔 시작 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 여러 스캔의 상태 일괄 조회. 실패 시 빈 목록.
 *
 * @param scanIds - 화면이 보유한 `scan_id`. 타 사용자 스캔 혼입 방지.
 */
export async function listScans(scanIds: number[]): Promise<Scan[]> {
  if (scanIds.length === 0) return [];

  try {
    const { data, error } = await apiClient.GET("/api/v1/data-connector/scans", {
      params: { query: { scan_id: scanIds.join(","), size: scanIds.length } },
    });
    if (error) return [];
    return data?.items ?? [];
  } catch {
    return [];
  }
}

/** 스캔 한 건의 현재 상태. */
export async function getScan(scanId: number): Promise<Scan> {
  const { data, error } = await apiClient.GET("/api/v1/data-connector/scans/{scan_id}", {
    params: { path: { scan_id: scanId } },
  });
  if (error || !data) throw new Error(`스캔 조회 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 취소 요청 시점에 이미 끝나 있던 스캔.
 *
 * @remarks
 * 항목이 적은 원천은 스캔이 1초 안에 종료되어, 사용자가 버튼을 누른 시점에 이미 완료된
 * 경우가 빈번. 이때 서버는 `scan_not_cancellable` 코드와 409 로 응답.
 */
export type ScanAlreadyFinished = { cancelled: false; scan: Scan };

/** 취소가 받아들여진 결과. `scan` 은 취소 요청 직후의 상태. */
export type ScanCancelled = { cancelled: true; scan: Scan };

/** {@link cancelScan} 의 결과. `cancelled` 로 분기. */
export type ScanCancelResult = ScanCancelled | ScanAlreadyFinished;

/** 종료된 스캔이라 취소 불가임을 알리는 서버 코드. 문구가 아닌 이 값으로 분기. */
const NOT_CANCELLABLE = "scan_not_cancellable";

/** 오류 본문이 {@link NOT_CANCELLABLE} 인지 여부. */
function isNotCancellable(error: unknown) {
  return (
    typeof error === "object" &&
    error !== null &&
    (error as { code?: unknown }).code === NOT_CANCELLABLE
  );
}

/**
 * 진행 중인 스캔 중단.
 *
 * @param scanId - 대상 스캔
 * @returns 취소 여부와 그 시점의 스캔 상태. 이미 종료된 스캔은 예외가 아니라
 *   `cancelled: false` 로 반환. 취소 실패가 아니라 취소할 대상이 없는 상태
 */
export async function cancelScan(scanId: number): Promise<ScanCancelResult> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/scans/{scan_id}/cancel", {
    params: { path: { scan_id: scanId } },
  });

  // 409 응답에 스캔의 현재 상태가 미포함이라 별도 조회 필요.
  if (isNotCancellable(error)) return { cancelled: false, scan: await getScan(scanId) };

  if (error || !data) throw new Error(`스캔 취소 실패: ${detailOf(error)}`);
  return { cancelled: true, scan: data };
}

/** 동일 조건으로 재스캔. */
export async function rerunScan(scanId: number): Promise<Scan> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/scans/{scan_id}/rerun", {
    params: { path: { scan_id: scanId } },
  });
  if (error || !data) throw new Error(`스캔 재실행 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 스캔이 찾은 항목 한 페이지. 실패 시 빈 목록.
 *
 * @param filter - 검색어·압축 포함 여부·페이지 번호(1부터)·페이지당 행 수
 */
export async function listScanItems(
  scanId: number,
  filter: { q?: string; include_archives?: boolean; page?: number; size?: number } = {},
): Promise<ScanItemPage> {
  try {
    const { data, error } = await apiClient.GET("/api/v1/data-connector/scans/{scan_id}/items", {
      params: {
        path: { scan_id: scanId },
        query: {
          q: filter.q || undefined,
          include_archives: filter.include_archives,
          page: filter.page ?? 1,
          size: filter.size,
        },
      },
    });
    if (error) return EMPTY_ITEMS;
    return data ?? EMPTY_ITEMS;
  } catch {
    return EMPTY_ITEMS;
  }
}

/**
 * 선택 변경.
 *
 * @param input - `item_ids` 는 해당 항목만, `all` 은 `q` 필터에 걸린 전체.
 */
export async function updateSelection(
  scanId: number,
  input: SelectionUpdate,
): Promise<SelectionResult> {
  const { data, error } = await apiClient.PATCH("/api/v1/data-connector/scans/{scan_id}/items", {
    params: { path: { scan_id: scanId } },
    body: input,
  });
  if (error || !data) throw new Error(`선택 변경 실패: ${detailOf(error)}`);
  return data;
}
