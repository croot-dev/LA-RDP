"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  extractionBlocksQueryOptions,
  extractionTextQueryOptions,
} from "@/lib/queries/extractions";
import { ExtractionView } from "./extraction-view";
import { buildExtractionModel } from "./model";

export function ExtractionContent({
  split,
  jobId,
  runId,
  inputName,
}: {
  split: boolean;
  jobId: number;
  runId: string;
  inputName: string;
}) {
  const markdown = useQuery(extractionTextQueryOptions(jobId, runId, "extracted.md"));
  const document = useQuery(extractionTextQueryOptions(jobId, runId, "document.json"));
  const blocks = useQuery(extractionBlocksQueryOptions(jobId, runId));
  const model = useMemo(
    () =>
      buildExtractionModel({
        run_id: runId,
        input_name: inputName,
        markdown: markdown.data,
        document: document.data,
        blocks: blocks.data,
      }),
    [runId, inputName, markdown.data, document.data, blocks.data],
  );
  return (
    <ExtractionView
      split={split}
      jobId={jobId}
      sourceModel={model}
      markdownState={markdown}
      blocksState={blocks}
      metadataState={document}
    />
  );
}
