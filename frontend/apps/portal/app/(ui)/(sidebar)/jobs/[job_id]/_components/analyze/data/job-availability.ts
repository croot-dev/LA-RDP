import type { JobPipelineDetails } from "@/lib/api/jobs";

export function hasSemanticResults(details: JobPipelineDetails | undefined) {
  return Boolean(
    details?.stages.some((stage) => stage.id === "semantic" && stage.counts.completed > 0),
  );
}
export function analysisRevision(details: JobPipelineDetails | undefined) {
  return (details?.stages ?? [])
    .filter((stage) => stage.id === "semantic")
    .map((stage) => `${stage.id}:${stage.status}:${stage.counts.completed}:${stage.counts.failed}`)
    .join("|");
}
