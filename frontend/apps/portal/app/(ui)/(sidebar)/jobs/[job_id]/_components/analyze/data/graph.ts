import { documentIndex, semanticId } from "./documents";
import { MAX_GRAPH_EDGES, MAX_GRAPH_NODES } from "./limits";
import { meaningScope, type MeaningScopeRequest } from "./meaning-scope";
import { relationGroups } from "./relation-groups";
import {
  isMeaning,
  ITEM_RELATION_LABELS,
  itemIdOf,
  itemNodeId,
  type AnalysisData,
  type AnalysisGraph,
  type GraphEdge,
  type MeaningItem,
} from "./types";

interface Request extends MeaningScopeRequest {
  selectedId?: string | null;
  items?: MeaningItem[];
}

/** 선택 문서의 누적 탐색 범위와 실제 의미 관계를 구성한다. */
export function buildAnalysisGraph(data: AnalysisData, request: Request = {}): AnalysisGraph {
  return buildAnalysisScope(data, request).graph;
}

/**
 * 그래프와 목록 범위.
 *
 * @remarks
 * 목록은 그래프 노드 상한과 무관하게 범위 전체(`eligible`) 사용. 같은 범위 계산을
 * 그래프와 목록이 공유해야 둘의 범위가 어긋나지 않기 때문.
 */
export function buildAnalysisScope(
  data: AnalysisData,
  request: Request = {},
): { graph: AnalysisGraph; eligible: MeaningItem[] } {
  const document = request.selectedId
    ? documentIndex(data.documents).get(request.selectedId)
    : null;
  if (!document) return { graph: { nodes: [], edges: [] }, eligible: [] };
  const items = (request.items ?? []).filter((item) => item.docId === semanticId(document));
  const { info, groups, shown, eligible, graphEligible, parents, roots, neighborhood } =
    meaningScope(items, request);
  const shownIds = new Set(shown.map((item) => item.id));
  const eligibleIds = new Set([
    ...graphEligible.map((item) => item.id),
    ...(info.itemId ? [info.itemId] : []),
  ]);
  const allIds = new Set(items.filter(isMeaning).map((item) => item.id));
  const allLinks = new Map<string, GraphEdge>();
  for (const item of items.filter((item) => allIds.has(item.id)))
    for (const relation of item.relations)
      if (
        relation.targetType === "item" &&
        relation.targetId !== item.id &&
        allIds.has(relation.targetId)
      ) {
        const id = `meaning:${item.id}:${relation.predicate}:${relation.targetId}`;
        allLinks.set(id, {
          id,
          source: itemNodeId(item.id),
          target: itemNodeId(relation.targetId),
          label: ITEM_RELATION_LABELS[relation.predicate] ?? relation.predicate,
          kind: "meaning",
          directed: true,
          predicate: relation.predicate,
        });
      }
  const links = new Map(
    [...allLinks].filter(([, edge]) => {
      const source = itemIdOf(edge.source),
        target = itemIdOf(edge.target);
      return (
        eligibleIds.has(source) &&
        eligibleIds.has(target) &&
        (!neighborhood ||
          Math.min(neighborhood.distances.get(source)!, neighborhood.distances.get(target)!) <
            info.depth)
      );
    }),
  );
  const visibleEdge = (edge: GraphEdge) =>
    shownIds.has(itemIdOf(edge.source)) && shownIds.has(itemIdOf(edge.target));
  const meaningEdges = [...links.values()].filter(visibleEdge);
  const tree: GraphEdge[] = [];
  const supplemental: GraphEdge[] = [];
  // 누적 확장 중에도 이미 노출한 연결이 사라지지 않도록 전체 범위에서 고정 우선순위를 계산한다.
  {
    const nodeParents = new Map(
      [...parents].map(([child, parent]) => [itemNodeId(child), itemNodeId(parent)]),
    );
    const connected = new Set<string>();
    for (const edge of links.values()) {
      const child =
        nodeParents.get(edge.source) === edge.target
          ? edge.source
          : nodeParents.get(edge.target) === edge.source
            ? edge.target
            : null;
      if (child && !connected.has(child)) {
        tree.push(edge);
        connected.add(child);
      } else supplemental.push(edge);
    }
  }
  const order = new Map(
    [...(info.itemId ? [info.itemId] : []), ...graphEligible.map((item) => item.id)].map(
      (id, index) => [itemNodeId(id), index],
    ),
  );
  supplemental.sort(
    (a, b) =>
      Math.max(order.get(a.source)!, order.get(a.target)!) -
      Math.max(order.get(b.source)!, order.get(b.target)!),
  );
  const membership = roots
    .filter((id) => shownIds.has(id))
    .map((id): GraphEdge => ({
      id: `contains:${document.id}:${id}`,
      source: document.id,
      target: itemNodeId(id),
      label: "문서 포함",
      kind: "contains",
      directed: false,
    }));
  const edges = [
    ...tree.filter(visibleEdge),
    ...supplemental
      .slice(0, MAX_GRAPH_EDGES - Math.min(MAX_GRAPH_NODES, eligibleIds.size))
      .filter(visibleEdge),
    ...membership,
  ];
  const omittedNodes = info.total - (shown.length - (info.itemId ? 1 : 0));
  const nodes: AnalysisGraph["nodes"] = [
    { id: document.id, label: document.name, kind: "document" },
    ...shown.map((item) => ({
      id: itemNodeId(item.id),
      label: item.text,
      kind: "item" as const,
      itemType: item.type,
      ...(neighborhood ? { depth: neighborhood.distances.get(item.id) } : {}),
    })),
  ];
  const clusters = relationGroups(
    nodes,
    edges,
    [...allLinks.values()],
    info.itemId ? itemNodeId(info.itemId) : null,
  );
  const graph: AnalysisGraph = {
    nodes,
    edges,
    exploration: info,
    ...(clusters.length ? { relationGroups: clusters } : {}),
    ...(groups.length ? { itemGroups: groups } : {}),
    ...(omittedNodes > 0 ? { omittedNodes } : {}),
    ...(meaningEdges.length + membership.length > edges.length
      ? { omittedEdges: meaningEdges.length + membership.length - edges.length }
      : {}),
  };
  return { graph, eligible };
}
