import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";

export const RELATION_KINDS = ["domain", "term", "expression", "rule"] as const;

/** 화면에서 숨긴 유형과 그 항목에 닿는 연결만 제외한다. 새로운 관계를 만들지 않는다. */
export function visibleRelations(
  nodes: readonly RelationNode[],
  edges: readonly RelationEdge[],
  kinds: readonly RelationNode["kind"][],
) {
  const visibleNodes = nodes.filter((node) => kinds.includes(node.kind));
  const ids = new Set(visibleNodes.map((node) => node.id));
  return {
    nodes: visibleNodes,
    edges: edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target)),
  };
}

export const KIND_LABELS: Record<RelationNode["kind"], string> = {
  domain: "도메인",
  term: "표준용어",
  expression: "변형표현",
  rule: "규칙",
};

export const STATUS_OPTIONS = [
  { code: "ACTIVE", name: "활성" },
  { code: "CANDIDATE", name: "검토 대기" },
  { code: "INACTIVE", name: "비활성" },
  { code: "REJECTED", name: "반려" },
] as const;

// 관계의 방향에 따라 선택한 항목에서 바라본 상대 항목의 역할을 표시한다.
const NEIGHBOR_LABELS: Record<string, { outgoing: string; incoming: string }> = {
  domain_parent: { outgoing: "하위 도메인", incoming: "상위 도메인" },
  domain_term: { outgoing: "소속 표준용어", incoming: "소속 도메인" },
  domain_rule: { outgoing: "소속 규칙", incoming: "소속 도메인" },
  term_parent: { outgoing: "하위 용어", incoming: "상위 용어" },
  term_expression: { outgoing: "변형표현", incoming: "기준 표준용어" },
  term_rule: { outgoing: "적용 규칙", incoming: "적용 대상 용어" },
};

export function connectedItems(
  selectedId: string,
  nodes: readonly RelationNode[],
  edges: readonly RelationEdge[],
) {
  const byId = new Map(nodes.map((node) => [node.id, node]));
  return edges.flatMap((edge) => {
    const outgoing = edge.source === selectedId;
    if (!outgoing && edge.target !== selectedId) return [];
    const node = byId.get(outgoing ? edge.target : edge.source);
    if (!node) return [];
    return [
      {
        edgeId: edge.id,
        node,
        label: NEIGHBOR_LABELS[edge.kind]?.[outgoing ? "outgoing" : "incoming"] ?? edge.label,
      },
    ];
  });
}

export function detailTarget(node: RelationNode): { kind: "term" | "rule"; id: number } | null {
  const id = Number(node.kind === "expression" ? node.metadata.term_id : node.entity_id);
  if (!Number.isSafeInteger(id) || id <= 0) return null;
  if (node.kind === "rule") return { kind: "rule", id };
  if (node.kind === "term" || node.kind === "expression") return { kind: "term", id };
  return null;
}
