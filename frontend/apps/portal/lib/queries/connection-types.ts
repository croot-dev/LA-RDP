import { queryOptions } from "@tanstack/react-query";

import { listConnectionTypes } from "@/lib/api/connections";

export const connectionTypesQueryOptions = queryOptions({
  queryKey: ["connection-types"],
  queryFn: listConnectionTypes,
  staleTime: Infinity,
});
