"""현재 거버넌스 객체의 저장된 참조 관계. 정책 스냅샷이나 추론 관계는 포함하지 않는다."""

from typing import Literal

from pydantic import BaseModel, Field


class RelationNode(BaseModel):
    id: str
    kind: Literal["domain", "term", "expression", "rule"]
    entity_id: str
    label: str
    description: str
    domain_cd: str | None
    status: str | None
    origin: str | None
    metadata: dict[str, str | None]


class RelationEdge(BaseModel):
    id: str
    source: str
    target: str
    kind: Literal[
        "domain_parent", "domain_term", "domain_rule", "term_parent", "term_expression", "term_rule"
    ]
    label: str


class RelationGraph(BaseModel):
    nodes: list[RelationNode]
    edges: list[RelationEdge]
    truncated: bool = Field(description="표시 한도로 생략한 검색 결과나 연결 객체가 있는지 여부")
    limit: int
    focus_id: str | None
