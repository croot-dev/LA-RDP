import { queryOptions } from "@tanstack/react-query";

import { ArtifactError } from "@/lib/api/artifacts";
import { getSemanticEnrichment } from "@/lib/api/semantic";

const SEMANTIC = "semantic";

export function semanticEnrichmentQueryOptions(jobId: number, runId: string, enabled = true) {
  return queryOptions({
    enabled,
    queryKey: [SEMANTIC, jobId, runId, "files", "enrichment.jsonl"],
    queryFn: ({ signal }) => getSemanticEnrichment(jobId, runId, signal),
    staleTime: Infinity,
    gcTime: 60_000,
    retry: (failureCount, error) =>
      !(error instanceof ArtifactError && error.status < 500) && failureCount < 1,
  });
}
