import { readJsonLines, type JsonLines } from "@/lib/jsonl";
import { getRunArtifactResponse, getRunArtifactText } from "./artifacts";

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
  /** `extracted.md`. 읽기용 표현이며 원본 문서가 아님 */
  markdown?: string | null;
  /** `document.json` */
  document?: string | null;
  /** `blocks.jsonl`. 블록 정보의 기준 */
  blocks?: string | JsonLines | null;
  /** 처리 경고가 담긴 매니페스트 */
  manifest?: string | null;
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
