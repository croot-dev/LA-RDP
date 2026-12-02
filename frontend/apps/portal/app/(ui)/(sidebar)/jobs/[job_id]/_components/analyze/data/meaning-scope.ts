import { DEFAULT_NODE_LIMIT, MAX_GRAPH_NODES, relationDepth } from "./limits";
import { meaningConnections } from "./meaning-connections";
import { selectMeaningItems } from "./meaning-groups";
import { meaningNeighborhood } from "./meaning-neighborhood";
import { itemNodeId, type MeaningExploration, type MeaningItem } from "./types";

export interface MeaningScopeRequest {
  selectedItemId?: string | null;
  depth?: number;
  type?: string | null;
  query?: string;
  limit?: number;
  expanded?: boolean;
  hiddenTypes?: string[];
}

/** 그래프는 앞선 범위를 유지하며 누적해서 펼친다. 목록 페이지와는 독립적이다. */
export function meaningScope(items: MeaningItem[], request: MeaningScopeRequest = {}) {
  const connections = meaningConnections(items);
  const ordered = connections.ordered;
  const selected = ordered.find((item) => item.id === request.selectedItemId) ?? null;
  const depth = relationDepth(request.depth);
  const query = request.query?.trim() ?? "";
  const mode: MeaningExploration["mode"] = selected
    ? "item"
    : query
      ? "search"
      : request.type
        ? "type"
        : request.expanded
          ? "items"
          : "overview";
  const neighborhood = selected ? meaningNeighborhood(selected, ordered, depth) : null;
  const visible =
    selected && request.hiddenTypes?.length
      ? meaningNeighborhood(selected, ordered, depth, request.hiddenTypes)
      : neighborhood;
  const candidates = ordered.filter((item) => {
    if (selected) return item.id !== selected.id && neighborhood!.distances.has(item.id);
    // 검색은 현재 유형이나 표시 중인 그래프 노드에 한정하지 않는다.
    if (query)
      return `${item.text} ${item.description ?? ""} ${item.id}`
        .toLocaleLowerCase()
        .includes(query.toLocaleLowerCase());
    return !request.type || item.type === request.type;
  });
  const eligible = candidates.filter((item) =>
    visible ? visible.distances.has(item.id) : !request.hiddenTypes?.includes(item.type),
  );
  if (visible) eligible.sort((a, b) => visible.distances.get(a.id)! - visible.distances.get(b.id)!);
  const scopedConnections = meaningConnections(eligible);
  // 관계 없는 항목도 그래프에 둔다. 연결 묶음 뒤에 오고 각자 문서 노드에 붙는다.
  const graphEligible = selected || query || request.type ? eligible : scopedConnections.ordered;
  const parents = visible?.parents ?? scopedConnections.parents;
  const roots = selected
    ? [selected.id]
    : [...scopedConnections.roots, ...scopedConnections.isolated.map((item) => item.id)];
  const limit = Math.max(
    selected ? depth + 1 : 2,
    Math.min(MAX_GRAPH_NODES, Math.trunc(request.limit || DEFAULT_NODE_LIMIT)),
  );
  const shownItems = graphEligible.slice(0, limit - (selected ? 1 : 0));
  // 제한선에서 새 연결 묶음의 중심 하나만 잘려 나오지 않게 한다. 관계 없는 항목은 그 자체로 완결.
  if (
    !selected &&
    !query &&
    !request.type &&
    shownItems.length < graphEligible.length &&
    scopedConnections.roots.includes(shownItems.at(-1)?.id ?? "")
  )
    shownItems.pop();
  const shown = selected ? [selected, ...shownItems] : shownItems;
  const groups = selectMeaningItems(candidates, 0).groups;
  for (const group of groups)
    group.nodeIds = shown
      .filter((item) => item.type === group.type && item.id !== selected?.id)
      .map((item) => itemNodeId(item.id));
  const info: MeaningExploration = {
    mode,
    type: request.type ?? null,
    query,
    itemId: selected?.id ?? null,
    depth,
    documentTotal: ordered.length,
    total: graphEligible.length,
    shown: shownItems.length,
    canExpand:
      Boolean(selected) && shownItems.length < graphEligible.length && limit < MAX_GRAPH_NODES,
  };
  return { info, shown, groups, eligible, graphEligible, parents, roots, neighborhood: visible };
}
