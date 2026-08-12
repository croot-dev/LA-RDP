"""도메인 모델 — 파이프라인을 흐르는 «레코드»의 모양.

계약(`ardp.core.contract`)이 «산출물을 가리키는 법»이라면, 여기는 그 산출물
**안에 들어 있는 한 줄**이다. 둘을 나누는 이유는 크기다. 계약은 봉투에 실려
프로세스를 건너지만, 도메인 레코드는 오브젝트 스토리지에만 있고 오케스트레이터는
한 줄도 보지 않는다.

전부 JSONL 한 줄로 직렬화된다 — 대용량을 스트리밍으로 읽어야 하기 때문이다.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceDocument:
    """커넥터가 «받은» 것. 파이프라인이 만든 사실이 하나도 없는 유일한 레코드."""

    source_id: str
    source_uri: str
    source_hash: str
    collected_at: str
    producer: str
    media_type: str = "text/plain"
    byte_size: int = 0
    text: str = ""
    labels: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ParsedDocument:
    """원문 → 구조. 이 단계까지는 «내용»이 보존된다."""

    source_id: str
    title: str
    sections: tuple[dict[str, str], ...] = ()
    text: str = ""
    language: str = ""


@dataclass(frozen=True)
class Chunk:
    """검색·임베딩의 단위. `ordinal` 이 원문 안 위치를 남긴다 — 역추적에 쓴다."""

    chunk_id: str
    source_id: str
    ordinal: int
    text: str
    char_start: int = 0
    char_end: int = 0
    section: str = ""


@dataclass(frozen=True)
class Embedding:
    """벡터. **차원과 정규화가 값과 같이 다닌다** — 계약 위반을 값에서 잡기 위해."""

    chunk_id: str
    vector: tuple[float, ...]
    dimension: int
    normalization: str
    model: str


@dataclass(frozen=True)
class Entity:
    entity_id: str
    kind: str
    name: str
    chunk_ids: tuple[str, ...] = ()
    confidence: float = 0.0
    attributes: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class Relation:
    relation_id: str
    kind: str
    source_entity: str
    target_entity: str
    chunk_ids: tuple[str, ...] = ()
    confidence: float = 0.0


@dataclass(frozen=True)
class Decision:
    """거버넌스 판정. **근거(`rationale`)가 없는 판정은 감사에 쓸 수 없다.**"""

    subject_id: str
    subject_kind: str
    classification: str
    action: str  # allow | redact | deny
    rule_id: str
    rationale: str
    policy_version: str
    decided_at: str = ""


__all__ = [
    "Chunk",
    "Decision",
    "Embedding",
    "Entity",
    "ParsedDocument",
    "Relation",
    "SourceDocument",
]
