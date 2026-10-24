import type { Domain } from "@/lib/api/terms";
import { compareDomainPrefixes, domainPrefix, domainPrefixLabel } from "@/lib/domain-code";
import { domainSubtreeCodes } from "@/lib/domain-tree";

export interface DomainPrefixOption {
  code: string;
  name: string;
}

/** 코드 접두사로 분류한다. 알려진 분류가 앞, 나머지는 값 순서. */
export function prefixOptions(domains: readonly Domain[]): DomainPrefixOption[] {
  return [...new Set(domains.map((domain) => domainPrefix(domain.code)))]
    .sort(compareDomainPrefixes)
    .map((prefix) => ({ code: prefix, name: domainPrefixLabel(prefix) }));
}

/**
 * 분류와 검색어로 거른 도메인 목록.
 *
 * @param prefix - 코드 접두사. null이면 전체, 빈 문자열이면 미분류
 * @param keyword - 코드 또는 이름의 부분 일치. 대소문자 무시
 */
export function filterDomains(
  domains: readonly Domain[],
  {
    prefix,
    keyword,
    domainCode,
  }: { prefix: string | null; keyword: string; domainCode?: string | null },
): Domain[] {
  const needle = keyword.trim().toLowerCase();
  const subtree = domainCode ? domainSubtreeCodes(domains, domainCode) : null;
  return domains.filter(
    (domain) =>
      (prefix === null || domainPrefix(domain.code) === prefix) &&
      (!subtree || subtree.has(domain.code)) &&
      (!needle ||
        domain.code.toLowerCase().includes(needle) ||
        domain.name.toLowerCase().includes(needle)),
  );
}
