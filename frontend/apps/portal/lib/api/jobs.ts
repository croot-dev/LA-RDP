import { apiClient } from "@/lib/api/client";

import { filePage, scan, spec, type FilePage, type Scan, type Spec } from "./jobs.schema";

// Job 생성의 1단계(Source 설정)가 부르는 것들. 전부 door 를 지난다.

export async function createSpec(input: {
  name: string;
  connection_id: string;
  include_archives: boolean;
}): Promise<Spec> {
  const { data, error } = await apiClient.POST("/api/mock/data-connector/specs", {
    body: input,
  });
  if (error) throw new Error(`수집 정의 생성 실패: ${String(error)}`);
  return spec.parse(data);
}

/**
 * 스캔을 «접수»한다. 결과를 기다리지 않는다.
 *
 * 동기로 기다리면 파일이 많은 원천에서 요청이 끊기고, 화면은 스캔이 «실패»한
 * 것으로 읽는다 — 실제로는 돌고 있는데. 그래서 202 를 받고 상태를 묻는다.
 */
export async function startScan(specId: string): Promise<Scan> {
  const { data, error } = await apiClient.POST("/api/mock/data-connector/scan", {
    body: { spec_id: specId },
  });
  if (error) throw new Error(`스캔 시작 실패: ${String(error)}`);
  return scan.parse(data);
}

export async function getScan(scanId: string): Promise<Scan> {
  const path = `/api/mock/data-connector/scan/${scanId}` as const;
  const { data, error } = await apiClient.GET(path);
  if (error) throw new Error(`스캔 조회 실패: ${String(error)}`);
  return scan.parse(data);
}

export async function cancelScan(scanId: string): Promise<Scan> {
  const path = `/api/mock/data-connector/scan/${scanId}/cancel` as const;
  const { data, error } = await apiClient.POST(path);
  if (error) throw new Error(`스캔 취소 실패: ${String(error)}`);
  return scan.parse(data);
}

/** 검색어·페이지가 본문에 들어간다 — 경로에 넣으면 프록시마다 상한이 달라진다. */
export async function listFiles(input: {
  spec_id: string;
  query?: string;
  offset?: number;
  limit?: number;
}): Promise<FilePage> {
  const { data, error } = await apiClient.POST("/api/mock/data-connector/spec-files", {
    body: input,
  });
  if (error) throw new Error(`파일 목록 조회 실패: ${String(error)}`);
  return filePage.parse(data);
}

export async function setSelected(specId: string, fileIds: string[], value: boolean) {
  const { error } = await apiClient.POST("/api/mock/data-connector/spec-files/select", {
    body: { spec_id: specId, file_ids: fileIds, value },
  });
  if (error) throw new Error(`파일 선택 변경 실패: ${String(error)}`);
}

export async function setExcluded(specId: string, fileIds: string[], value: boolean) {
  const { error } = await apiClient.POST("/api/mock/data-connector/spec-files/exclude", {
    body: { spec_id: specId, file_ids: fileIds, value },
  });
  if (error) throw new Error(`파일 제외 변경 실패: ${String(error)}`);
}

/** 선택 확정. 이 목록이 수집 대상이 된다. 빈 확정은 apiClient 가 400 으로 거절한다. */
export async function applySpec(specId: string): Promise<Spec> {
  const { data, error } = await apiClient.POST("/api/mock/data-connector/apply", {
    body: { spec_id: specId },
  });
  if (error) throw new Error(`수집 정의 확정 실패: ${String(error)}`);
  return spec.parse(data);
}
