import { apiClient } from "@/lib/api";

import { filePage, scan, spec, type FilePage, type Scan, type Spec } from "./schema";

// Job 생성의 1단계(Source 설정)가 부르는 것들. 전부 door 를 지난다.

export async function createSpec(input: {
  name: string;
  connection_id: string;
  include_archives: boolean;
}): Promise<Spec> {
  const raw = await apiClient<unknown>("/data-connector/specs", {
    method: "POST",
    body: JSON.stringify(input),
  });
  return spec.parse(raw);
}

/**
 * 스캔을 «접수»한다. 결과를 기다리지 않는다.
 *
 * 동기로 기다리면 파일이 많은 원천에서 요청이 끊기고, 화면은 스캔이 «실패»한
 * 것으로 읽는다 — 실제로는 돌고 있는데. 그래서 202 를 받고 상태를 묻는다.
 */
export async function startScan(specId: string): Promise<Scan> {
  const raw = await apiClient<unknown>("/data-connector/scan", {
    method: "POST",
    body: JSON.stringify({ spec_id: specId }),
  });
  return scan.parse(raw);
}

export async function getScan(scanId: string): Promise<Scan> {
  return scan.parse(await apiClient<unknown>(`/data-connector/scan/${scanId}`));
}

export async function cancelScan(scanId: string): Promise<Scan> {
  const raw = await apiClient<unknown>(`/data-connector/scan/${scanId}/cancel`, { method: "POST" });
  return scan.parse(raw);
}

/** 검색어·페이지가 본문에 들어간다 — 경로에 넣으면 프록시마다 상한이 달라진다. */
export async function listFiles(input: {
  spec_id: string;
  query?: string;
  offset?: number;
  limit?: number;
}): Promise<FilePage> {
  const raw = await apiClient<unknown>("/data-connector/spec-files", {
    method: "POST",
    body: JSON.stringify(input),
  });
  return filePage.parse(raw);
}

export async function setSelected(specId: string, fileIds: string[], value: boolean) {
  await apiClient("/data-connector/spec-files/select", {
    method: "POST",
    body: JSON.stringify({ spec_id: specId, file_ids: fileIds, value }),
  });
}

export async function setExcluded(specId: string, fileIds: string[], value: boolean) {
  await apiClient("/data-connector/spec-files/exclude", {
    method: "POST",
    body: JSON.stringify({ spec_id: specId, file_ids: fileIds, value }),
  });
}

/** 선택 확정. 이 목록이 수집 대상이 된다. 빈 확정은 apiClient 가 400 으로 거절한다. */
export async function applySpec(specId: string): Promise<Spec> {
  const raw = await apiClient<unknown>("/data-connector/apply", {
    method: "POST",
    body: JSON.stringify({ spec_id: specId }),
  });
  return spec.parse(raw);
}
