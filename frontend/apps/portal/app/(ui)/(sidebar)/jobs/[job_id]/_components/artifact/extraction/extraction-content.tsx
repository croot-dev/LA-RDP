"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, type ReactNode } from "react";
import {
  extractionBlocksQueryOptions,
  extractionInputQueryOptions,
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
  const input = useQuery(extractionInputQueryOptions(jobId, runId));
  const model = useMemo(
    () =>
      buildExtractionModel({
        run_id: runId,
        input_name: inputName,
        input_uri: input.data,
        blocks: blocks.data,
      }),
    [runId, inputName, input.data, blocks.data],
  );
  return (
    <ExtractionView
      jobId={jobId}
      sourceModel={model}
      blocksState={blocks}
      view={view}
      renderSide={renderSide}
    />
  );
}
