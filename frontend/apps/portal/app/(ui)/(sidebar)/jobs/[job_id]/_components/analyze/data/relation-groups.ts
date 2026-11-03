import {
  RELATION_GROUP_EDGE_THRESHOLD,
  RELATION_GROUP_MIN_SIZE,
  RELATION_GROUP_NODE_THRESHOLD,
} from "./limits";
import type { GraphEdge, GraphNode, RelationGroup } from "./types";

/** 다른 연결이 없는 말단 항목만 같은 중심·관계·방향으로 묶는다. */
export function relationGroups(
  nodes: GraphNode[],
  edges: GraphEdge[],
  allEdges: GraphEdge[],
  focusedId?: string | null,
): RelationGroup[] {
  const meaningEdges = edges.filter((edge) => edge.kind === "meaning");
  if (
    nodes.filter((node) => node.kind === "item").length <= RELATION_GROUP_NODE_THRESHOLD &&
    meaningEdges.length <= RELATION_GROUP_EDGE_THRESHOLD
  )
    return [];
  const incident = new Map<string, GraphEdge[]>();
  for (const edge of allEdges) {
    if (edge.kind !== "meaning") continue;
    for (const id of [edge.source, edge.target]) {
      if (!incident.has(id)) incident.set(id, []);
      incident.get(id)!.push(edge);
    }
  }
  const visibleEdges = new Set(meaningEdges.map((edge) => edge.id));
  const groups = new Map<string, RelationGroup>();
  for (const node of nodes) {
    if (node.kind !== "item" || node.id === focusedId) continue;
    const connections = incident.get(node.id) ?? [];
    if (connections.length !== 1) continue;
    const edge = connections[0];
    if (!visibleEdges.has(edge.id) || !edge.predicate) continue;
    const incoming = edge.source === node.id;
    const anchorId = incoming ? edge.target : edge.source;
    // 단일 쌍 양쪽을 서로 묶지 않는다.
    if ((incident.get(anchorId)?.length ?? 0) < RELATION_GROUP_MIN_SIZE) continue;
    const id = `relation-group:${JSON.stringify([anchorId, edge.predicate, incoming])}`;
    if (!groups.has(id))
      groups.set(id, {
        id,
        label: edge.label,
        anchorId,
        predicate: edge.predicate,
        incoming,
        nodeIds: [],
        edgeIds: [],
      });
    groups.get(id)!.nodeIds.push(node.id);
    groups.get(id)!.edgeIds.push(edge.id);
  }
  return [...groups.values()].filter((group) => group.nodeIds.length >= RELATION_GROUP_MIN_SIZE);
}
