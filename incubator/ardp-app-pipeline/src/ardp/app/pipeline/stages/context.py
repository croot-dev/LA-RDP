"""단계가 도는 데 필요한 것 — 조립은 «진입점»의 일이다.

단계가 스스로 설정을 읽거나 연결을 만들면 테스트에서 갈아 끼울 자리가 없어진다.
그래서 이 dataclass 를 받기만 한다.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..adapters.repository import Repository
from ..adapters.storage import ObjectStore
from ..settings import PipelineSettings


@dataclass(slots=True)
class Context:
    repo: Repository
    settings: PipelineSettings
    run_ref: str
    store: ObjectStore | None = None

    def require_store(self) -> ObjectStore:
        if self.store is None:
            raise RuntimeError(
                "이 단계에는 오브젝트 스토리지가 필요하다 — .env 의 ARDP_S3_* 를 확인한다"
            )
        return self.store


__all__ = ["Context"]
