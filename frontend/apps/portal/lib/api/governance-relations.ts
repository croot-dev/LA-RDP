import type { paths } from "@ardp/api-client";

import { apiClient, detailOf } from "./client";

type Operation = paths["/api/v1/governance/relations"]["get"];
export type RelationFilter = NonNullable<Operation["parameters"]["query"]>;
export type RelationResult = Operation["responses"][200]["content"]["application/json"];
export type RelationNode = RelationResult["nodes"][number];
export type RelationEdge = RelationResult["edges"][number];

export async function getGovernanceRelations(query: RelationFilter, signal?: AbortSignal) {
  const { data, error } = await apiClient.GET("/api/v1/governance/relations", {
    params: { query },
    signal,
  });
  if (!data) throw new Error(detailOf(error));
  return data;
}
