import { apiClient } from "@/lib/api";

import {
  filePage,
  scan,
  spec,
  specFile,
  type FilePage,
  type Scan,
  type Spec,
  type SpecFile,
} from "./schema";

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

/**
 * **파일 하나**를 원천에서 오브젝트 스토리지로 옮긴다 (DC-F101).
 *
 * 파일 단위인 이유는 재시도다 — 237개를 한 요청으로 보내면 200번째에서 실패했을 때
 * 무엇을 다시 해야 하는지 아무도 모른다. 돌려받는 것은 갱신된 파일 한 줄이고,
 * `object_key` 가 「어디로 갔는가」의 답이다.
 */
export async function collectFile(specId: string, fileId: string): Promise<SpecFile> {
  const raw = await door<unknown>("/data-connector/collect", {
    method: "POST",
    body: JSON.stringify({ spec_id: specId, file_id: fileId }),
  });
  return specFile.parse(raw);
}

//: 수집 대상을 «전부» 끌어오는 한 페이지의 크기. 화면의 표(20개)와 다른 이유는
//: 이것이 사람이 읽는 페이지가 아니라 대상 목록을 모으는 조회이기 때문이다.
const TARGET_PAGE = 500;

/** 확정된 정의의 «수집 대상 전부». 화면의 현재 페이지에 보이는 것만 올리지 않는다. */
export async function listTargets(specId: string): Promise<SpecFile[]> {
  const targets: SpecFile[] = [];
  for (let offset = 0; ; offset += TARGET_PAGE) {
    const page = await listFiles({ spec_id: specId, offset, limit: TARGET_PAGE });
    targets.push(...page.files.filter((file) => file.selected && !file.excluded));
    if (offset + page.files.length >= page.total || page.files.length === 0) return targets;
  }
}
