import type { Domain } from "@/lib/api/terms";

export { domainsQueryOptions } from "@/lib/queries/domains";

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
