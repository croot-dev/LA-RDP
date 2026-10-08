import { readJsonLines, type JsonLines } from "@/lib/jsonl";
import { getRunArtifactResponse, getRunArtifactText } from "./artifacts";
import { apiClient, detailOf } from "./client";

/**
 * run 다운로드 API를 통한 추출 산출물 조회와 블록 검토 기록.
 *
 * @remarks
 * 산출물은 실제 다운로드 API를 사용한다. 사용자 검토 기록은 별도 mock 계약을 유지한다.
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

/** 사용자 검토 상태. 기록이 없으면 미검토. */
export type UserReviewStatus = "confirmed" | "edited" | "held";

/** 블록 하나의 사용자 검토 기록. 원래 산출물과 별도 보관. */
export interface BlockReview {
  block_id: string;
  status: UserReviewStatus;
  /** 수정본 텍스트. 수정하지 않았으면 `null` */
  edited_text: string | null;
  /** 수정한 블록 유형. 수정하지 않았으면 `null` */
  edited_type: string | null;
  reason: string | null;
  reviewer: string;
  reviewed_at: string;
}

/** 검토 저장 요청 본문. */
export interface BlockReviewInput {
  status: UserReviewStatus;
  edited_text?: string | null;
  edited_type?: string | null;
  reason?: string | null;
}

/** 유효한 run 식별자인지 확인. 아니면 요청 전에 예외. */
function assertRunId(runId: string) {
  if (!runId.trim()) throw new Error("추출 실행 식별자가 없습니다.");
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

/** 추출 실행 하나에 기록된 사용자 검토 목록. */
export async function listBlockReviews(runId: string): Promise<BlockReview[]> {
  assertRunId(runId);
  const { data, error } = await apiClient.GET("/api/mock/extractor/runs/{run_id}/reviews", {
    params: { path: { run_id: runId } },
  });
  if (error || !data) throw new Error(`검토 기록 조회 실패: ${detailOf(error)}`);
  return (data as { items: BlockReview[] }).items;
}

/** 블록 하나의 사용자 검토 저장. 기존 기록은 대체. */
export async function saveBlockReview(
  runId: string,
  blockId: string,
  input: BlockReviewInput,
): Promise<BlockReview> {
  assertRunId(runId);
  const { data, error } = await apiClient.PUT(
    "/api/mock/extractor/runs/{run_id}/reviews/{block_id}",
    { params: { path: { run_id: runId, block_id: blockId } }, body: input },
  );
  if (error || !data) throw new Error(`검토 저장 실패: ${detailOf(error)}`);
  return data as BlockReview;
}
