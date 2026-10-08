import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";

import { ArtifactError } from "@/lib/api/artifacts";
import {
  getExtractionBlocks,
  getExtractionText,
  listBlockReviews,
  saveBlockReview,
  type BlockReviewInput,
} from "@/lib/api/extractions";

const EXTRACTIONS = "extractions";

/** 파일 내용을 캐시한다. 만료되는 서명 URL은 캐시하지 않는다. */
export function extractionTextQueryOptions(
  jobId: number,
  runId: string,
  filename: "extracted.md" | "document.json",
) {
  return queryOptions({
    queryKey: [EXTRACTIONS, jobId, runId, "files", filename],
    queryFn: ({ signal }) => getExtractionText(jobId, runId, filename, signal),
    staleTime: Infinity,
    gcTime: 60_000,
    retry: retryArtifact,
  });
}

export function extractionBlocksQueryOptions(jobId: number, runId: string) {
  return queryOptions({
    queryKey: [EXTRACTIONS, jobId, runId, "files", "blocks.jsonl"],
    queryFn: ({ signal }) => getExtractionBlocks(jobId, runId, signal),
    staleTime: Infinity,
    gcTime: 60_000,
    retry: retryArtifact,
  });
}

function retryArtifact(failureCount: number, error: Error) {
  if (error instanceof ArtifactError && error.status < 500) return false;
  return failureCount < 1;
}

/** 추출 실행 하나의 사용자 검토 기록. */
export function blockReviewsQueryOptions(runId: string) {
  return queryOptions({
    queryKey: [EXTRACTIONS, runId, "reviews"],
    queryFn: () => listBlockReviews(runId),
  });
}

/**
 * 블록 검토 저장.
 *
 * @remarks
 * 낙관적 업데이트 미적용. 저장 실패 시 완료된 것처럼 보이면 안 되므로 성공 응답 뒤에만
 * 기록을 다시 조회.
 */
export function useSaveBlockReview(runId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ blockId, input }: { blockId: string; input: BlockReviewInput }) =>
      saveBlockReview(runId, blockId, input),
    onSuccess: () => client.invalidateQueries({ queryKey: [EXTRACTIONS, runId, "reviews"] }),
  });
}
