"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  extractionBlocksQueryOptions,
  extractionTextQueryOptions,
} from "@/lib/queries/extractions";
import type { ArtifactState } from "../_components/artifact-panel-state";
import { buildExtractionModel, type ExtractionModel } from "./model";

/** 추출 산출물 조회. 여러 패널에서 호출해도 요청은 한 번. */
export function useExtractionModel(
  jobId: number,
  runId: string,
): { model: ExtractionModel; state: ArtifactState } {
  const blocks = useQuery(extractionBlocksQueryOptions(jobId, runId));
  const document = useQuery(extractionTextQueryOptions(jobId, runId, "document.json"));
  const model = useMemo(
    () => buildExtractionModel({ run_id: runId, blocks: blocks.data, document: document.data }),
    [runId, blocks.data, document.data],
  );
  return {
    model,
    state: {
      isPending: blocks.isPending || document.isPending,
      isError: blocks.isError || document.isError,
      error: blocks.error ?? document.error,
      refetch: () => Promise.all([blocks.refetch(), document.refetch()]),
    },
  };
}
