"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import {
  extractionBlocksQueryOptions,
  extractionInputQueryOptions,
} from "@/lib/queries/extractions";
import { ExtractionView } from "./extraction-view";
import { buildExtractionModel } from "./model";

export function ExtractionContent({
  jobId,
  runId,
  inputName,
}: {
  jobId: number;
  runId: string;
  inputName: string;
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
  return <ExtractionView jobId={jobId} sourceModel={model} blocksState={blocks} />;
}
