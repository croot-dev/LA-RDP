import { queryOptions } from "@tanstack/react-query";

import { ArtifactError } from "@/lib/api/artifacts";
import {
  getExtractionBlocks,
  getExtractionInputUri,
  getExtractionSourceText,
  getExtractionText,
} from "@/lib/api/extractions";

const EXTRACTIONS = "extractions";

export function extractionSourceTextQueryOptions(jobId: number, runId: string) {
  return queryOptions({
    queryKey: [EXTRACTIONS, jobId, runId, "source-text"],
    queryFn: ({ signal }) => getExtractionSourceText(jobId, runId, signal),
    staleTime: Infinity,
    gcTime: 60_000,
    retry: false,
  });
}

export function extractionInputQueryOptions(jobId: number, runId: string) {
  return queryOptions({
    queryKey: [EXTRACTIONS, jobId, runId, "input"],
    queryFn: ({ signal }) => getExtractionInputUri(jobId, runId, signal),
    staleTime: Infinity,
    retry: false,
  });
}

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
