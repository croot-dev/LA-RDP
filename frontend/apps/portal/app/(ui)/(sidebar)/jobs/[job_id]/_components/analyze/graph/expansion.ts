import type { AnalysisGraph } from "../data/types";
import { relationGroupNodeId } from "./relation-group-layout";
import type { GraphViewState } from "./viewport";

export function expansionPositions(
  graph: AnalysisGraph,
  focusedId: string | null,
  saved?: GraphViewState,
) {
  if (!saved) return new Map<string, { x: number; y: number }>();
  const positions = new Map(saved.positions);
  let index = 0;
  for (const node of graph.nodes) {
    if (positions.has(node.id)) continue;
    const edge = graph.edges.find(
      (edge) =>
        (edge.source === node.id && positions.has(edge.target)) ||
        (edge.target === node.id && positions.has(edge.source)),
    );
    const group = graph.relationGroups?.find((group) => group.nodeIds.includes(node.id));
    const anchorId = edge ? (edge.source === node.id ? edge.target : edge.source) : null;
    const anchor = (group ? positions.get(relationGroupNodeId(group.id)) : null) ??
      (anchorId ? positions.get(anchorId) : null) ??
      (focusedId ? positions.get(focusedId) : null) ?? { x: 0, y: 0 };
    const angle = index++ * 2.399963;
    const radius = 55 + 12 * Math.sqrt(index);
    positions.set(node.id, {
      x: anchor.x + Math.cos(angle) * radius,
      y: anchor.y + Math.sin(angle) * radius,
    });
  }
  return positions;
}
