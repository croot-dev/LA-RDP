import type { BlockReview, BlockReviewInput, UserReviewStatus } from "@/lib/api/extractions";

const STATUSES: readonly UserReviewStatus[] = ["confirmed", "edited", "held"];

/**
 * run 별 블록 검토 기록. 서버 프로세스가 살아 있는 동안만 유지.
 *
 * @remarks
 * `globalThis` 에 두는 이유는 개발 서버가 모듈을 다시 불러와도 기록을 유지하기 위함.
 */
const store: Map<string, Map<string, BlockReview>> = ((
  globalThis as { __ardpBlockReviews?: Map<string, Map<string, BlockReview>> }
).__ardpBlockReviews ??= new Map());

/** run 하나의 검토 기록 목록. */
export function reviewsOf(runId: string): BlockReview[] {
  return [...(store.get(runId)?.values() ?? [])];
}

/**
 * 검토 기록 저장.
 *
 * @returns 저장한 기록. 입력이 규칙에 맞지 않으면 오류 문구
 */
export function saveReview(
  runId: string,
  blockId: string,
  input: Partial<BlockReviewInput>,
): BlockReview | string {
  if (!input.status || !STATUSES.includes(input.status)) return "검토 상태가 올바르지 않습니다.";
  const editedText = input.edited_text ?? null;
  const editedType = input.edited_type ?? null;
  if (input.status === "edited" && editedText === null && editedType === null) {
    return "수정 시 텍스트나 블록 유형 중 하나는 바꿔야 합니다.";
  }
  const review: BlockReview = {
    block_id: blockId,
    status: input.status,
    edited_text: input.status === "edited" ? editedText : null,
    edited_type: input.status === "edited" ? editedType : null,
    reason: input.reason?.trim() || null,
    reviewer: "mock-reviewer",
    reviewed_at: new Date().toISOString(),
  };
  const reviews = store.get(runId) ?? new Map<string, BlockReview>();
  reviews.set(blockId, review);
  store.set(runId, reviews);
  return review;
}
