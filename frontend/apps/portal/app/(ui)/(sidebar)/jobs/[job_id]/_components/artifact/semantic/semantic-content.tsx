"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { semanticEnrichmentQueryOptions } from "@/lib/queries/semantic";
import { ArtifactPanelState } from "../_components/artifact-panel-state";
import { buildSemanticModel } from "./model";
import { SemanticView } from "./semantic-view";

export function SemanticContent({
  jobId,
  runId,
  enabled,
}: {
  jobId: number;
  runId: string;
  enabled: boolean;
}) {
  const enrichment = useQuery(semanticEnrichmentQueryOptions(jobId, runId, enabled));
  const model = useMemo(() => buildSemanticModel(enrichment.data), [enrichment.data]);
  return (
    <ArtifactPanelState query={enrichment}>
      <SemanticView model={model} />
    </ArtifactPanelState>
  );
}
