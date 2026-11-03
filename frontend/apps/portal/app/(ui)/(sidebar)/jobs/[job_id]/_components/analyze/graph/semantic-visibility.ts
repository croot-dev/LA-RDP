import { itemNodeId, type AnalysisGraph, type GraphNode } from "../data/types";
import { visibleRelationGroups } from "./relation-group-layout";

export const itemCategory = (type: string) => `item:${type}`;
export const clusterCategory = (id: string) => `cluster:${id}`;
export const memberCategory = (id: string, type: string) => `member:${id}:${type}`;

const focusNodeId = (graph: AnalysisGraph) =>
  graph.exploration?.itemId ? itemNodeId(graph.exploration.itemId) : null;

export function meaningNodeCategory(graph: AnalysisGraph, node: GraphNode) {
  if (node.kind === "document") return "document";
  if (node.id === focusNodeId(graph)) return "focus";
  const group = graph.relationGroups?.find((group) => group.nodeIds.includes(node.id));
  return group ? memberCategory(group.id, node.itemType ?? "") : itemCategory(node.itemType ?? "");
}

/** 경계 부근에서 휠을 움직여도 묶음과 세부 항목이 반복해서 깜빡이지 않게 한다. */
export function detailLevel(relativeZoom: number, expanded: boolean) {
  return expanded ? relativeZoom > 1.15 : relativeZoom >= 1.45;
}

export function semanticCategories(
  graph: AnalysisGraph,
  hiddenTypes: string[],
  expanded: boolean,
  openedGroups: ReadonlySet<string> = new Set(),
) {
  const groups = visibleRelationGroups(graph.relationGroups ?? []);
  const focusId = focusNodeId(graph);
  const visible = graph.nodes.filter(
    (node) =>
      node.kind === "document" || node.id === focusId || !hiddenTypes.includes(node.itemType ?? ""),
  );
  const visibleIds = new Set(visible.map((node) => node.id));
  const collapsed = groups.filter(
    (group) =>
      !expanded &&
      !openedGroups.has(group.id) &&
      visibleIds.has(group.anchorId) &&
      group.nodeIds.some((id) => visibleIds.has(id)),
  );
  const hiddenMembers = new Set(collapsed.flatMap((group) => group.nodeIds));
  return [
    ...new Set([
      "document",
      "focus",
      ...visible
        .filter((node) => !hiddenMembers.has(node.id))
        .map((node) => meaningNodeCategory(graph, node)),
      ...collapsed.map((group) => clusterCategory(group.id)),
    ]),
  ];
}
