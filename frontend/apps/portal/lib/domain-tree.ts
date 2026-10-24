import { compareDomainPrefixes, domainPrefix, domainPrefixLabel } from "./domain-code";

/** 도메인 API의 코드·이름·분류·부모 관계로 구성하는 선택 항목. */
export interface DomainOption {
  code: string;
  name: string;
  parent_cd: string | null;
}

export interface DomainNode {
  id: string;
  domain: DomainOption | null;
  name: string;
  parent: DomainNode | null;
  children: DomainNode[];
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
    const parentCode = node.domain?.parent_cd;
    let parent = parentCode ? byCode.get(parentCode) : undefined;
    const prefix = domainPrefix(node.id);
    if (parent && domainPrefix(parent.id) !== prefix) parent = undefined;
    // 순환 연결은 끊어 잘못된 데이터가 있어도 항목을 조회·선택할 수 있게 한다.
    const visited = new Set([node.id]);
    for (let ancestor = parent; ancestor; ancestor = ancestor.parent ?? undefined) {
      if (visited.has(ancestor.id)) {
        parent = undefined;
        break;
      }
      visited.add(ancestor.id);
    }
    if (!parent) {
      parent = groups.get(prefix);
      if (!parent) {
        parent = {
          id: `@prefix:${prefix}`,
          domain: null,
          name: domainPrefixLabel(prefix),
          parent: null,
          children: [],
        };
        groups.set(prefix, parent);
      }
    }
    node.parent = parent;
    parent.children.push(node);
  }
  const sort = (node: DomainNode) => {
    node.children.sort((a, b) => a.id.localeCompare(b.id));
    node.children.forEach(sort);
  };
  const roots = [...groups.entries()]
    .sort(([a], [b]) => compareDomainPrefixes(a, b))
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
