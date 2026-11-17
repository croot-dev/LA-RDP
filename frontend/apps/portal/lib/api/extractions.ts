import { readJsonLines, type JsonLines } from "@/lib/jsonl";
import { getRunArtifactResponse, getRunArtifactText, getStorageTextPreview } from "./artifacts";
import { apiClient, detailOf } from "./client";

/**
 * run 다운로드 API를 통한 추출 산출물 조회.
 *
 * @remarks
 * 산출물은 실제 다운로드 API를 사용한다.
 *
 * @packageDocumentation
 */

/**
 * 추출 실행 하나의 산출물 입력.
 *
 * @remarks
 * MD·문서 정보는 원문, 블록은 클라이언트에서 줄 단위로 파싱한 결과를 전달한다.
 * 문자열 블록은 샘플 입력에 사용한다. 미조회는 undefined, 확인된 파일 누락은 null.
 */
export interface ExtractionFiles {
  run_id: string;
  input_name?: string;
  /** 추출 run의 실제 입력 파일 경로. 표시명은 확장자 없는 Jira 제목일 수 있다. */
  input_uri?: string;
  /** `extracted.md`. 읽기용 표현이며 원본 문서가 아님 */
  markdown?: string | null;
  /** `blocks.jsonl`. 블록 정보의 기준 */
  blocks?: string | JsonLines | null;
  /** `document.json`. 섹션 ID·제목·블록 범위의 기준 */
  document?: string | null;
  /** 처리 경고가 담긴 매니페스트 */
  manifest?: string | null;
}

/** 추출 run이 실제로 입력받은 원본 파일의 스토리지 URI. */
export async function getExtractionInputUri(
  jobId: number,
  runId: string,
  signal?: AbortSignal,
): Promise<string> {
  const { data, error } = await apiClient.GET("/api/v1/jobs/definitions/runs/{run_id}", {
    params: { path: { run_id: runId } },
    signal,
  });
  if (error || !data) throw new Error(`추출 입력 조회 실패: ${detailOf(error)}`);
  if (data.job_id !== jobId || data.run_id !== runId) {
    throw new Error("요청한 추출 실행과 입력 정보가 다릅니다.");
  }
  return data.input_uri;
}

/** 실제 추출 입력을 조회한다. extracted.md를 원본으로 대신 사용하지 않는다. */
export async function getExtractionSourceText(jobId: number, runId: string, signal?: AbortSignal) {
  const uri = await getExtractionInputUri(jobId, runId, signal);
  if (!/^s3:\/\/[^/]+\/.+/i.test(uri) || uri.endsWith("/")) {
    throw new Error("원본 파일의 스토리지 경로를 확인할 수 없습니다.");
  }
  return { ...(await getStorageTextPreview(uri, signal)), uri };
}

/** 블록 파일은 전체 문자열 변환을 거치지 않고 줄 단위로 파싱한다. */
export async function getExtractionBlocks(
  jobId: number,
  runId: string,
  signal?: AbortSignal,
): Promise<JsonLines> {
  const response = await getRunArtifactResponse(jobId, runId, "blocks.jsonl", signal);
  return readJsonLines(response, signal);
}

export function getExtractionText(
  jobId: number,
  runId: string,
  filename: "extracted.md" | "document.json",
  signal?: AbortSignal,
) {
  return getRunArtifactText(jobId, runId, filename, signal);
}
