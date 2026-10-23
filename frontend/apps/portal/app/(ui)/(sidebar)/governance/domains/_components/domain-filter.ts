import type { Domain } from "@/lib/api/terms";
import { domainSubtreeCodes } from "@/lib/domain-tree";

/** 도메인 코드 접두사 → 축 이름. `gov_domain` 의 `{축}-{분류코드}` 규칙(`schema/010`). */
const AXIS_LABEL: Record<string, string> = {
  IND: "산업",
  TEC: "기술",
  BFN: "기능",
};

export interface DomainAxisOption {
  code: string;
  name: string;
}

/**
 * 도메인 코드의 축 접두사.
 *
 * @returns `IND-58222` 이면 `IND`. 접두사가 없는 코드는 빈 문자열
 */
export function axisOf(code: string): string {
  const index = code.indexOf("-");
  return index > 0 ? code.slice(0, index) : "";
}

export function axisLabel(axis: string): string {
  return AXIS_LABEL[axis] ?? (axis || "기타");
}

/** 목록에 실제로 있는 축만. 알려진 축(`IND` · `TEC` · `BFN`)이 앞, 나머지는 코드순. */
export function axisOptions(domains: readonly Domain[]): DomainAxisOption[] {
  const known = Object.keys(AXIS_LABEL);
  const rank = (axis: string) => {
    const index = known.indexOf(axis);
    return index < 0 ? known.length : index;
  };
  return [...new Set(domains.map((domain) => axisOf(domain.code)))]
    .sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))
    .map((axis) => ({ code: axis, name: axisLabel(axis) }));
}

/**
 * 축과 검색어로 거른 도메인 목록.
 *
 * @param axis - 축 접두사. 빈 값이면 전체
 * @param keyword - 코드 또는 이름의 부분 일치. 대소문자 무시
 */
export function filterDomains(
  domains: readonly Domain[],
  {
    axis,
    keyword,
    domainCode,
  }: { axis: string | null; keyword: string; domainCode?: string | null },
): Domain[] {
  const needle = keyword.trim().toLowerCase();
  const subtree = domainCode ? domainSubtreeCodes(domains, domainCode) : null;
  return domains.filter(
    (domain) =>
      (axis === null || axisOf(domain.code) === axis) &&
      (!subtree || subtree.has(domain.code)) &&
      (!needle ||
        domain.code.toLowerCase().includes(needle) ||
        domain.name.toLowerCase().includes(needle)),
  );
}
