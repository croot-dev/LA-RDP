"""관계 탐색 응답 스키마. 저장된 참조 관계만 포함하고 정책 스냅샷 · 추론 관계는 미포함."""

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
    domain_cds: list[str] = Field(
        default_factory=list,
        description=(
            "탐색 대상 용어·규칙이 있는 도메인과 상위 도메인. 필터·탐색 범위·표시 한도와 무관"
        ),
    )
    nodes: list[RelationNode]
    edges: list[RelationEdge]
    truncated: bool = Field(description="표시 한도로 생략한 검색 결과나 연결 객체가 있는지 여부")
    limit: int
    focus_id: str | None
