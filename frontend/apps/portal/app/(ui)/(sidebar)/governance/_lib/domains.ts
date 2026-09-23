import { queryOptions } from "@tanstack/react-query";

import { listDomains, type Domain } from "@/lib/api/terms";

/**
 * 도메인 코드표 질의.
 *
 * @remarks
 * 용어와 규칙이 같은 코드표를 읽는다. 키를 한곳에 두어 두 화면이 각각 요청하지
 * 않도록 한다.
 */
export const domainsQueryOptions = queryOptions({
  queryKey: ["governance-codes", "domains"],
  queryFn: listDomains,
  staleTime: 300_000,
});

/**
 * Domain 코드의 화면 표시명을 찾는다.
 *
 * @remarks
 * 선택지를 화면에 적어 두지 않는다. `gov_domain` 은 코드표이고 고객마다 값이 달라,
 * 목록을 코드에 두면 도메인이 늘 때마다 화면을 고쳐야 한다.
 *
 * @param domains - {@link domainsQueryOptions} 결과. 아직 도착 전이면 `undefined`
 * @param code - 찾을 도메인 코드
 * @returns `이름(코드)` 형식. 코드표에 없거나 미도착이면 코드 그대로
 */
export function getDomainLabel(domains: Domain[] | undefined, code: string) {
  const name = domains?.find((domain) => domain.code === code)?.name;
  return name ? `${name}(${code})` : code;
}
