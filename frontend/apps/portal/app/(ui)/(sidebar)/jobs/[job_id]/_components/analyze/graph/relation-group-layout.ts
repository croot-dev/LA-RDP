import type { RelationGroup } from "../data/types";

const GROUP_NODE_PREFIX = "__meaning-group:";

export function visibleRelationGroups(groups: RelationGroup[]) {
  return groups.filter((group) => group.nodeIds.length > 0);
}

/** 접힌 연결 묶음을 대신하는 그래프 노드 ID. */
export const relationGroupNodeId = (id: string) => `${GROUP_NODE_PREFIX}${id}`;
export const isRelationGroupNode = (nodeId: string) => nodeId.startsWith(GROUP_NODE_PREFIX);
export const RELATION_GROUP_COLOR = "#64748B";

/** 같은 중심에 연결된 말단 항목을 배치하되 실제 관계의 방향은 연결선에 유지한다. */
export function relationGroupLayout(
  groups: RelationGroup[],
  anchors: ReadonlyMap<string, { x: number; y: number }> = new Map(),
) {
  return groups.map((group, index) => {
    const siblings = groups.filter((candidate) => candidate.anchorId === group.anchorId);
    const siblingIndex = siblings.findIndex((candidate) => candidate.id === group.id);
    const angle =
      siblings.length > 1
        ? (2 * Math.PI * siblingIndex) / siblings.length - Math.PI / 2
        : index * 2.399963 - Math.PI / 2;
    const radius = 36 + Math.sqrt(group.nodeIds.length) * 12;
    const distance = 130 + radius;
    const anchor = anchors.get(group.anchorId) ?? { x: 0, y: 0 };
    const x = anchor.x + Math.cos(angle) * distance;
    const y = anchor.y + Math.sin(angle) * distance;
    return {
      group,
      x,
      y,
      positions: group.nodeIds.map((id, i) => {
        const angle = i * 2.399963;
        const r = 18 + Math.sqrt((i + 0.5) / group.nodeIds.length) * radius * 0.65;
        return { id, x: x + Math.cos(angle) * r, y: y + Math.sin(angle) * r };
      }),
    };
  });
}

export function groupCircle(points: { x: number; y: number }[]) {
  if (!points.length) return null;
  const x = (Math.min(...points.map((p) => p.x)) + Math.max(...points.map((p) => p.x))) / 2;
  const y = (Math.min(...points.map((p) => p.y)) + Math.max(...points.map((p) => p.y))) / 2;
  return { x, y, radius: Math.max(38, ...points.map((p) => Math.hypot(p.x - x, p.y - y) + 24)) };
}
