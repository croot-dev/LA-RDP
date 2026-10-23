/** 도메인 API의 코드·이름만으로 재사용할 수 있는 선택 항목. */
export interface DomainOption {
  code: string;
  name: string;
}

export interface DomainNode {
  id: string;
  domain: DomainOption | null;
  name: string;
  parent: DomainNode | null;
  children: DomainNode[];
}

const AXES = ["IND", "TEC", "BFN"];
const AXIS_NAMES: Record<string, string> = { IND: "산업", TEC: "기술", BFN: "기능" };

/** schema/010_domain_classification.sql의 산업 대분류와 중분류 관계.
 * 숫자 코드의 접두사로 알 수 없는 관계만 명시한다. 분류표 개정 시 함께 확인한다.
 */
const INDUSTRY_SECTIONS: readonly (readonly [string, number, number])[] = [
  ["A", 1, 3],
  ["B", 5, 8],
  ["C", 10, 34],
  ["D", 35, 35],
  ["E", 36, 39],
  ["F", 41, 42],
  ["G", 45, 47],
  ["H", 49, 52],
  ["I", 55, 56],
  ["J", 58, 63],
  ["K", 64, 66],
  ["L", 68, 68],
  ["M", 70, 73],
  ["N", 74, 76],
  ["O", 84, 84],
  ["P", 85, 85],
  ["Q", 86, 87],
  ["R", 90, 91],
  ["S", 94, 96],
  ["T", 97, 98],
  ["U", 99, 99],
];

export function domainParentCode(code: string): string | null {
  if (/^IND-\d{2}$/.test(code)) {
    const division = Number(code.slice(4));
    const section = INDUSTRY_SECTIONS.find(
      ([, start, end]) => division >= start && division <= end,
    );
    return section ? `IND-${section[0]}` : null;
  }
  if (/^IND-\d{3,5}$/.test(code)) return code.slice(0, -1);
  if (/^TEC-\d{6}$/.test(code) || /^BFN-(?:\d{4}|\d{6})$/.test(code)) return code.slice(0, -2);
  if (/^TEC-\d{4}$/.test(code)) return code.slice(0, 5);
  return null;
}

export function buildDomainTree(domains: readonly DomainOption[]) {
  const byCode = new Map<string, DomainNode>();
  for (const domain of domains) {
    byCode.set(domain.code, {
      id: domain.code,
      domain,
      name: domain.name,
      parent: null,
      children: [],
    });
  }
  const groups = new Map<string, DomainNode>();
  for (const node of byCode.values()) {
    const parentCode = domainParentCode(node.id);
    let parent = parentCode ? byCode.get(parentCode) : undefined;
    if (!parent) {
      const axis = node.id.includes("-") ? node.id.split("-")[0] : "";
      parent = groups.get(axis);
      if (!parent) {
        parent = {
          id: `@axis:${axis}`,
          domain: null,
          name: AXIS_NAMES[axis] ?? (axis || "기타"),
          parent: null,
          children: [],
        };
        groups.set(axis, parent);
      }
    }
    node.parent = parent;
    parent.children.push(node);
  }
  const sort = (node: DomainNode) => {
    node.children.sort((a, b) => a.id.localeCompare(b.id));
    node.children.forEach(sort);
  };
  const rank = (axis: string) => (AXES.includes(axis) ? AXES.indexOf(axis) : AXES.length);
  const roots = [...groups.entries()]
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([, node]) => node);
  roots.forEach(sort);
  return { roots, byCode };
}

export function domainPath(node: DomainNode): DomainNode[] {
  const path: DomainNode[] = [];
  for (let current: DomainNode | null = node; current; current = current.parent)
    path.unshift(current);
  return path;
}

/** 선택한 도메인 자신과 모든 하위 항목. 접두사 비교로 다른 분류가 섞이지 않게 한다. */
export function domainSubtreeCodes(domains: readonly DomainOption[], code: string): Set<string> {
  const node = buildDomainTree(domains).byCode.get(code);
  const codes = new Set<string>();
  const visit = (item: DomainNode) => {
    codes.add(item.id);
    item.children.forEach(visit);
  };
  if (node) visit(node);
  return codes;
}

export interface DomainTreeRow {
  node: DomainNode;
  depth: number;
}

export function domainTreeRows(
  roots: DomainNode[],
  expanded: ReadonlySet<string>,
  keyword: string,
): DomainTreeRow[] {
  const needle = keyword.trim().toLowerCase();
  const rows: DomainTreeRow[] = [];
  const visit = (node: DomainNode, depth: number) => {
    if (needle) {
      if (node.domain && `${node.id} ${node.name}`.toLowerCase().includes(needle))
        rows.push({ node, depth: 0 });
      node.children.forEach((child) => visit(child, 0));
    } else {
      rows.push({ node, depth });
      if (expanded.has(node.id)) node.children.forEach((child) => visit(child, depth + 1));
    }
  };
  roots.forEach((root) => visit(root, 0));
  return rows;
}
