"""ArtifactRef — **산출물을 가리키는 유일한 방법.**

파이프라인의 어떤 단계도 다음 단계에 «데이터»를 넘기지 않는다. 넘기는 것은 언제나
이 참조다. 그래야 세 가지가 동시에 성립한다.

    · 오케스트레이터 봉투가 작다        (16KB 상한 — io_manager.py)
    · 파드가 갈려도 의존이 이어진다      (URI 는 어디서나 같은 것을 가리킨다)
    · 계보가 «사후 추정»이 아니다        (digest 가 그 순간의 내용을 고정한다)

digest 가 있기 때문에 「이 산출물이 그때 그 산출물인가」를 나중에 물을 수 있다.
uri 만 있으면 덮어쓰기 이후 같은 질문에 답할 수 없다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import StrEnum


class ArtifactKind(StrEnum):
    """산출물의 «종류». 단계 이름과 다르다 — 한 단계가 여러 종류를 낼 수 있다."""

    DOCUMENTS = "documents"
    PARSED = "parsed"
    CHUNKS = "chunks"
    EMBEDDINGS = "embeddings"
    SEMANTICS = "semantics"
    RELATIONS = "relations"
    DECISIONS = "decisions"
    DATAPACK = "datapack"


def digest_of(payload: bytes) -> str:
    """내용 주소. 접두사를 붙여 두면 나중에 알고리즘을 바꿔도 옛 값이 읽힌다."""
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"


@dataclass(frozen=True)
class ArtifactRef:
    """산출물 하나에 대한 «전부». 데이터는 여기 없다 — uri 가 가리킨다."""

    kind: str
    uri: str
    digest: str
    record_count: int = 0
    produced_by: str = ""  # 이 산출물을 만든 단계 (StepName)
    run_id: str = ""
    partition: str | None = None
    produced_at: str = ""  # ISO8601 UTC
    media_type: str = "application/x-ndjson"
    labels: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.uri:
            raise ValueError(
                "ArtifactRef.uri 는 비어 있을 수 없다 — 가리키지 못하는 참조는 참조가 아니다"
            )
        if not self.digest.startswith("sha256:"):
            raise ValueError(f"digest 형식이 아니다: {self.digest!r}")

    @property
    def short_digest(self) -> str:
        return self.digest.split(":", 1)[1][:12]
