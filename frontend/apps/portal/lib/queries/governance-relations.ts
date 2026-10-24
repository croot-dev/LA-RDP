import { queryOptions } from "@tanstack/react-query";

import { getGovernanceRelations, type RelationFilter } from "@/lib/api/governance-relations";

export const relationsQueryOptions = (filter: RelationFilter) =>
  queryOptions({
    queryKey: ["governance-relations", filter],
    queryFn: ({ signal }) => getGovernanceRelations(filter, signal),
  });
