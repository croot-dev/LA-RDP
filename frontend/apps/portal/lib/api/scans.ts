import type { components } from "@ardp/api-client";

import { apiClient, detailOf } from "@/lib/api/client";

/**
 * `ardp-connector` 의 scan API. connection API 는 `./connections` 에 있다.
 *
 * @packageDocumentation
 */

type Schemas = components["schemas"];

/** 스캔 한 건의 진행 상태와 집계. */
export type Scan = Schemas["DataConnector_ScanOut"];

/** 스캔 요청. `source_path` 는 어디부터 수집할지. */
export type ScanCreate = Schemas["DataConnector_ScanCreate"];

/** 스캔이 찾아낸 항목 하나. 파일일 수도 테이블일 수도 있다. */
export type ScanItem = Schemas["DataConnector_ScanItemOut"];

/** 항목 한 쪽. `selected_count` 는 쪽이 아니라 스캔 전체 기준. */
export type ScanItemPage = Schemas["DataConnector_ScanItemPage"];

/** 선택 변경 요청. `item_ids` 를 주면 그 항목만, `all` 이면 필터에 걸린 전체. */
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

/** 스캔을 접수한다. 결과는 폴링으로 확인한다. */
export async function startScan(input: ScanCreate): Promise<Scan> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/scans", { body: input });
  if (error || !data) throw new Error(`스캔 시작 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 여러 스캔의 상태를 한 번에 조회한다. 실패하면 빈 목록.
 *
 * @param scanIds - 화면이 들고 있는 `scan_id`. 이것만 조회해 남의 스캔이 섞이지 않는다.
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

/** 진행 중인 스캔을 멈춘다. */
export async function cancelScan(scanId: number): Promise<Scan> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/scans/{scan_id}/cancel", {
    params: { path: { scan_id: scanId } },
  });
  if (error || !data) throw new Error(`스캔 취소 실패: ${detailOf(error)}`);
  return data;
}

/** 같은 조건으로 다시 스캔한다. */
export async function rerunScan(scanId: number): Promise<Scan> {
  const { data, error } = await apiClient.POST("/api/v1/data-connector/scans/{scan_id}/rerun", {
    params: { path: { scan_id: scanId } },
  });
  if (error || !data) throw new Error(`스캔 재실행 실패: ${detailOf(error)}`);
  return data;
}

/**
 * 스캔이 찾은 항목 한 쪽. 실패하면 빈 목록.
 *
 * @param filter - 검색어·압축 포함 여부·쪽 번호(**1부터**)·쪽당 행 수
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
 * 선택을 바꾼다.
 *
 * @param input - `item_ids` 는 그 항목만, `all` 은 `q` 필터에 걸린 전체.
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
