/** 분류는 첫 접두사로 구분하고, 계층은 API의 parent_cd로 연결한다. */
const PREFIX_LABELS = new Map([
  ["IND", "산업"],
  ["TEC", "기술"],
  ["BFN", "기능"],
]);
const PREFIXES = [...PREFIX_LABELS.keys()];

export function domainPrefix(code: string): string {
  const separator = code.indexOf("-");
  return separator < 0 ? "" : code.slice(0, separator);
}

export function domainPrefixLabel(prefix: string): string {
  return prefix ? (PREFIX_LABELS.get(prefix) ?? prefix) : "미분류";
}

export function compareDomainPrefixes(a: string, b: string): number {
  const rank = (prefix: string) => {
    const index = PREFIXES.indexOf(prefix);
    return index < 0 ? PREFIXES.length : index;
  };
  return rank(a) - rank(b) || a.localeCompare(b);
}
