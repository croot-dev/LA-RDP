"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { semanticEnrichmentQueryOptions } from "@/lib/queries/semantic";
import { ArtifactPanelState } from "../_components/artifact-panel-state";
import type { BlockLink } from "../_components/block-link";
import { buildSemanticModel } from "./model";
import { SemanticView } from "./semantic-view";

/**
 * 의미분석 결과를 조회해 표시.
 *
 * @remarks
 * 마운트가 곧 조회. 의미분석 결과를 보기 전에는 이 컴포넌트를 마운트하지 않아야 미리 호출되지 않음.
 */
export function SemanticContent({
  jobId,
  runId,
  link,
}: {
  jobId: number;
  runId: string;
  link?: BlockLink;
}) {
  const enrichment = useQuery(semanticEnrichmentQueryOptions(jobId, runId));
  const model = useMemo(() => buildSemanticModel(enrichment.data), [enrichment.data]);
  return (
    <ArtifactPanelState query={enrichment}>
      <SemanticView model={model} link={link} />
    </ArtifactPanelState>
  );
}
