import { describe, expect, it } from "vitest";

import type { RelationEdge, RelationNode } from "@/lib/api/governance-relations";

import {
  connectedItems,
  detailTarget,
  mostConnectedNode,
  RELATION_KINDS,
  visibleRelations,
} from "./relation-selection";

function node(kind: RelationNode["kind"], entityId: string, metadata = {}): RelationNode {
  return {
    id: `${kind}:${entityId}`,
    kind,
    entity_id: entityId,
    label: "항목",
    description: "",
    domain_cd: null,
    status: null,
    origin: null,
    metadata,
  };
}

describe("connectedItems", () => {
  const parent = node("domain", "IND-A");
  const child = node("domain", "IND-01");
  const term = node("term", "1");
  const rule = node("rule", "1");
  const nodes = [parent, child, term, rule];
  const edges: RelationEdge[] = [
    {
      id: "parent",
      source: parent.id,
      target: child.id,
      kind: "domain_parent",
      label: "하위 도메인",
    },
    { id: "domain", source: child.id, target: term.id, kind: "domain_term", label: "소속 용어" },
    { id: "rule", source: term.id, target: rule.id, kind: "term_rule", label: "적용 규칙" },
  ];

  it("연결된 항목 수가 가장 많은 노드를 고르고 동률이면 기존 순서를 유지한다", () => {
    expect(mostConnectedNode(nodes, edges)?.id).toBe(child.id);
    expect(mostConnectedNode([parent, term, child, rule], edges)?.id).toBe(term.id);
    expect(mostConnectedNode([], [])).toBeUndefined();
  });

  it("중복 연결·자기 연결·숨겨진 항목은 연결 수를 부풀리지 않는다", () => {
    const extras: RelationEdge[] = [
      { ...edges[0]!, id: "duplicate" },
      { ...edges[0]!, id: "self", source: parent.id, target: parent.id },
      { ...edges[0]!, id: "missing", source: parent.id, target: "missing" },
    ];
    expect(mostConnectedNode(nodes, [...edges, ...extras])?.id).toBe(child.id);
    expect(mostConnectedNode([parent, rule], edges)?.id).toBe(parent.id);
  });

  it("선택한 쪽에서 본 상하위 관계를 구분한다", () => {
    expect(connectedItems(parent.id, nodes, edges)[0]?.label).toBe("하위 도메인");
    expect(connectedItems(child.id, nodes, edges).map((item) => item.label)).toEqual([
      "상위 도메인",
      "소속 표준용어",
    ]);
    expect(connectedItems(rule.id, nodes, edges)[0]?.label).toBe("적용 대상 용어");
  });

  it("서로 다른 종류의 동일 숫자 ID를 혼동하거나 생략된 노드에 연결하지 않는다", () => {
    expect(connectedItems(term.id, nodes, edges).map((item) => item.node.id)).toEqual([
      child.id,
      rule.id,
    ]);
    expect(
      connectedItems(
        term.id,
        nodes.filter((item) => item.kind !== "rule"),
        edges,
      ),
    ).toHaveLength(1);
  });
});

describe("detailTarget", () => {
  it("변형표현은 자신의 ID 대신 기준 표준용어 상세를 연다", () => {
    expect(detailTarget(node("expression", "70", { term_id: "9" }))).toEqual({
      kind: "term",
      id: 9,
    });
    expect(detailTarget(node("rule", "70"))).toEqual({ kind: "rule", id: 70 });
  });

  it("도메인이나 유효한 참조가 없는 항목에서는 상세 API를 호출하지 않는다", () => {
    expect(detailTarget(node("domain", "IND-A"))).toBeNull();
    expect(detailTarget(node("expression", "70"))).toBeNull();
    expect(detailTarget(node("expression", "70", { term_id: null }))).toBeNull();
  });
});

describe("표시 유형 필터", () => {
  const domain = node("domain", "TEC-A");
  const term = node("term", "1");
  const expression = node("expression", "1");
  const rule = node("rule", "1");
  const nodes = [domain, term, expression, rule];
  const edges: RelationEdge[] = [
    {
      id: "domain-term",
      source: domain.id,
      target: term.id,
      kind: "domain_term",
      label: "소속 용어",
    },
    {
      id: "term-expression",
      source: term.id,
      target: expression.id,
      kind: "term_expression",
      label: "변형표현",
    },
    { id: "term-rule", source: term.id, target: rule.id, kind: "term_rule", label: "적용 규칙" },
  ];

  it("숨긴 유형의 양쪽 연결을 제외하고 남은 고립 노드나 실제 관계를 바꾸지 않는다", () => {
    const filtered = visibleRelations(nodes, edges, ["domain", "expression", "rule"]);
    expect(filtered.nodes.map((item) => item.id)).toEqual([domain.id, expression.id, rule.id]);
    expect(filtered.edges).toEqual([]);
    expect(visibleRelations(nodes, edges, ["term", "rule"]).edges).toEqual([edges[2]]);
  });

  it("모두 숨겼다가 전체 표시해도 원본 항목과 연결은 보존된다", () => {
    expect(visibleRelations(nodes, edges, [])).toEqual({ nodes: [], edges: [] });
    expect(visibleRelations(nodes, edges, RELATION_KINDS)).toEqual({ nodes, edges });
    expect(nodes).toHaveLength(4);
    expect(edges).toHaveLength(3);
  });
});
