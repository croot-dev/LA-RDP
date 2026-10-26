import { queryOptions } from "@tanstack/react-query";

import { listDomains } from "@/lib/api/terms";

/** 거버넌스와 작업 생성에서 같은 도메인 코드표와 캐시를 사용한다. */
export const domainsQueryOptions = queryOptions({
  queryKey: ["governance-codes", "domains"],
  queryFn: listDomains,
  staleTime: 300_000,
});
