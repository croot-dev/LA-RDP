"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, type ReactNode } from "react";
import {
  extractionBlocksQueryOptions,
  extractionInputQueryOptions,
  extractionTextQueryOptions,
} from "@/lib/queries/extractions";
import type { ArtifactView, BlockLink } from "../_components/block-link";
import { ExtractionView } from "./extraction-view";
import { buildExtractionModel } from "./model";

export function ExtractionContent({
  jobId,
  runId,
  inputName,
  view = "extract",
  renderSide,
}: {
  jobId: number;
  runId: string;
  inputName: string;
  view?: ArtifactView;
  /** 의미분석 결과 영역. {@link ExtractionView} 로 그대로 전달 */
  renderSide?: (link: BlockLink) => ReactNode;
}) {
  const blocks = useQuery(extractionBlocksQueryOptions(jobId, runId));
  const document = useQuery(extractionTextQueryOptions(jobId, runId, "document.json"));
  const input = useQuery(extractionInputQueryOptions(jobId, runId));
  const model = useMemo(
    () =>
      buildExtractionModel({
        run_id: runId,
        input_name: inputName,
        input_uri: input.data,
        blocks: blocks.data,
        document: document.data,
      }),
    [runId, inputName, input.data, blocks.data, document.data],
  );
  return (
    <ExtractionView
      jobId={jobId}
      sourceModel={model}
      blocksState={{
        isPending: blocks.isPending || document.isPending,
        isError: blocks.isError || document.isError,
        error: blocks.error ?? document.error,
        refetch: () => Promise.all([blocks.refetch(), document.refetch()]),
      }}
      view={view}
      renderSide={renderSide}
    />
  );
}
