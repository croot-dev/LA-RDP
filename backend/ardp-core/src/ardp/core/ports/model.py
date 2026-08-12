"""모델 — Extract Processor · Domain Agent · Domain Orchestrator."""

from __future__ import annotations

from typing import Any, Protocol


class ExtractorPort(Protocol):
    """파싱 · 청킹 · 임베딩. 임베딩 계약은 모듈 리소스가 선언한다.

    `embedding_contract` 를 «값으로» 노출하는 이유: 자산 체크가 «선언된 계약»과
    «실제 산출»을 비교한다. 감춰 두면 호환성 검증이 성립하지 않는다.
    """

    name: str
    dimension: int

    @property
    def embedding_contract(self) -> dict[str, Any]: ...

    def parse(self, document: Any) -> Any: ...
    def chunk(self, parsed: Any) -> list[Any]: ...
    def embed(self, chunks: list[Any]) -> list[Any]: ...


class DomainAgentPort(Protocol):
    """의미와 관계를 «따로» 낸다.

    한 메서드로 묶으면 재시도 단위가 커지고, 관계 분석만 실패했을 때
    의미 분석을 다시 돌리게 된다 — StepName 이 둘로 나뉜 이유와 같다.
    """

    name: str
    model_version: str
    prompt_version: str

    def analyze_semantics(self, chunks: list[Any]) -> list[Any]: ...
    def analyze_relations(self, chunks: list[Any], entities: list[Any]) -> list[Any]: ...


class LLMPort(Protocol):
    """모든 모델 호출이 지나는 한 겹. 도메인 코드는 모델을 직접 부르지 않는다."""

    name: str
    model_version: str

    def complete_json(self, system: str, user: str, schema_hint: str) -> dict: ...
