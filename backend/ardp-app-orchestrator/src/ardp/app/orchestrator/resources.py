"""Dagster Resource — 자산이 컨테이너에 닿는 «유일한» 통로.

자산 함수 안에서 어댑터를 만들지 않는다. 여기서 주입받는다.

이 리소스가 실행에 쓰는 것은 **`JobRunnerPort` 하나뿐이다.**
저장소·LLM·추출기를 여기서 꺼내 «파이프라인 일에» 쓰기 시작하면 오케스트레이터
이미지가 엔진의 일을 하게 되고, 컴파일 경계가 무너진다.

`object_store` 는 예외이며 «봉투를 나르는 용도»로만 쓴다 (io_manager.py).
자산은 이것을 만지지 않는다.
"""

from __future__ import annotations

import dagster as dg
from ardp.autoconfigure import bootstrap


class ArdpResource(dg.ConfigurableResource):
    """부팅은 프로세스당 한 번. 자산마다 다시 조립하지 않는다."""

    profile: str | None = None

    _context = None

    def setup_for_execution(self, context: dg.InitResourceContext) -> None:
        self._context = bootstrap(profile=self.profile)

    def _ctx(self):
        if self._context is None:
            self._context = bootstrap(profile=self.profile)
        return self._context

    @property
    def runner(self):
        return self._ctx().get("runner")

    @property
    def object_store(self):
        """IOManager 가 봉투를 나를 때만 쓴다. 자산이 직접 쓰지 않는다."""
        return self._ctx().get("object")

    @property
    def embedding_contract(self) -> dict:
        """자산 체크가 «선언된 계약»과 «실제 산출»을 비교할 때 쓴다."""
        return self._ctx().env.get("components.extractor.embedding", {})

    @property
    def pool_limits(self) -> dict[str, int]:
        return self._ctx().env.get("components.runner.pool_limits", {})

    def operation_version(self, step: str) -> str:
        """연산 버전은 «설정»이다. op 안에 상수로 박으면 산출물과 어긋난다."""
        return str(self._ctx().env.get(f"pipeline.operations.{step}.version", "1"))
