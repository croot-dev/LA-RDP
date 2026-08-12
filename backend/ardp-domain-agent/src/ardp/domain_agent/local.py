"""domain_agent.local — DomainAgentPort 의 한 구현. **규칙 기반, LLM 없이.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── 왜 이것부터 만드는가 ────────────────────────────────────────────
의미 분석의 «품질»은 모델이 정하지만, 파이프라인이 증명해야 하는 것은 다른 것이다.

    · 엔티티가 어느 청크에서 나왔는지 되짚을 수 있는가   (chunk_ids)
    · 관계가 어느 엔티티 쌍을 잇는지 명확한가
    · 모델·프롬프트 «버전»이 산출물과 함께 기록되는가

이 셋은 모델이 무엇이든 성립해야 하고, 규칙 기반으로도 전부 검증된다.
PydanticAI 구현은 이 계약을 만족하는 «다른 한 벌»로 나중에 들어온다.
"""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from typing import Any

from ardp.autoconfigure import conditional_on_property
from ardp.core.domain import Entity, Relation

#: 규칙 하나 = 엔티티 종류 하나. 도메인이 늘면 여기가 아니라 product/ 가 자란다.
DEFAULT_PATTERNS: dict[str, str] = {
    "date": r"\b(20\d{2})[-./](0?[1-9]|1[0-2])[-./](0?[1-9]|[12]\d|3[01])\b",
    "code": r"\b[A-Z]{2,}[-_][A-Z0-9]{2,}\b",
    "amount": r"\b\d{1,3}(?:,\d{3})+(?:원|USD|KRW)?\b",
    "org": r"\b[가-힣]{2,}(?:주식회사|㈜|연구원|공사|공단)\b",
}


class LocalDomainAgent:
    """청크에서 엔티티를 뽑고, 같은 청크에 공존하는 엔티티를 관계로 잇는다."""

    name = "local"

    def __init__(
        self, patterns: dict[str, str], prompt_version: str, min_cooccurrence: int
    ) -> None:
        self._patterns = {k: re.compile(v) for k, v in patterns.items()}
        self.model_version = "local-rules-1"
        self.prompt_version = prompt_version
        self._min_cooccurrence = min_cooccurrence

    def analyze_semantics(self, chunks: list[dict[str, Any]]) -> list[Entity]:
        seen: dict[str, set[str]] = defaultdict(set)
        kinds: dict[str, str] = {}
        names: dict[str, str] = {}

        for chunk in chunks:
            text, chunk_id = str(chunk.get("text", "")), str(chunk.get("chunk_id", ""))
            for kind, pattern in self._patterns.items():
                for match in pattern.finditer(text):
                    name = match.group(0)
                    entity_id = _entity_id(kind, name)
                    seen[entity_id].add(chunk_id)
                    kinds[entity_id], names[entity_id] = kind, name

        return [
            Entity(
                entity_id=entity_id,
                kind=kinds[entity_id],
                name=names[entity_id],
                chunk_ids=tuple(sorted(chunk_ids)),
                confidence=min(1.0, 0.5 + 0.1 * len(chunk_ids)),
            )
            for entity_id, chunk_ids in sorted(seen.items())
        ]

    def analyze_relations(
        self, chunks: list[dict[str, Any]], entities: list[dict[str, Any]]
    ) -> list[Relation]:
        by_chunk: dict[str, list[str]] = defaultdict(list)
        for entity in entities:
            for chunk_id in entity.get("chunk_ids", ()):
                by_chunk[str(chunk_id)].append(str(entity.get("entity_id", "")))

        pairs: dict[tuple[str, str], set[str]] = defaultdict(set)
        for chunk_id, ids in by_chunk.items():
            ordered = sorted(set(ids))
            for left_index, left in enumerate(ordered):
                for right in ordered[left_index + 1 :]:
                    pairs[(left, right)].add(chunk_id)

        return [
            Relation(
                relation_id=_entity_id("cooccurs", f"{left}|{right}"),
                kind="cooccurs_with",
                source_entity=left,
                target_entity=right,
                chunk_ids=tuple(sorted(chunk_ids)),
                confidence=min(1.0, 0.4 + 0.15 * len(chunk_ids)),
            )
            for (left, right), chunk_ids in sorted(pairs.items())
            if len(chunk_ids) >= self._min_cooccurrence
        ]


def _entity_id(kind: str, name: str) -> str:
    return f"{kind}:{hashlib.blake2b(name.encode('utf-8'), digest_size=6).hexdigest()}"


@conditional_on_property("components.domain_agent.binding", having_value="local")
def autoconfigure(props: dict[str, Any]) -> LocalDomainAgent:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return LocalDomainAgent(
        patterns=dict(props.get("patterns", DEFAULT_PATTERNS)),
        prompt_version=str(props.get("prompt_version", "1")),
        min_cooccurrence=int(props.get("min_cooccurrence", 1)),
    )
