"""라우트가 쓰는 서비스와 저장소를 `app.state` 에서 꺼내 FastAPI 의존성으로 제공한다.

생성은 `app.py` 가 한다.
"""

from __future__ import annotations

from fastapi import Request

from src.config import Settings
from src.errors import StorageNotConfigured
from src.repositories.collect_runs import CollectRunRepository
from src.repositories.connections import ConnectionRepository
from src.repositories.scans import ScanRepository
from src.services.collect import CollectRunner
from src.services.connections import ConnectionService
from src.services.scans import ScanService
from src.storage import ObjectStore


def get_connection_service(request: Request) -> ConnectionService:
    settings: Settings = request.app.state.settings
    pool = request.app.state.pool
    return ConnectionService(
        ConnectionRepository(pool),
        warn_latency_ms=settings.probe_warn_latency_ms,
        probe_timeout_seconds=settings.source_timeout_seconds,
    )


def get_scan_service(request: Request) -> ScanService:
    return ScanService(
        ScanRepository(request.app.state.pool),
        get_connection_service(request),
        runner=getattr(request.app.state, "runner", None),
    )


def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_collect_repository(request: Request) -> CollectRunRepository:
    return CollectRunRepository(request.app.state.pool)


def get_collect_runner(request: Request) -> CollectRunner | None:
    """lifespan 이 등록한 수집 러너를 반환한다.

    없으면 `None` 이고, 접수만 저장되고 즉시 실행은 하지 않는다.


    lifespan 없이 만든 앱(테스트)에서도 라우트가 동작하게 하기 위해서다.
    """
    runner: CollectRunner | None = getattr(request.app.state, "collect_runner", None)
    return runner


def storage_ready(settings: Settings) -> bool:
    """오브젝트 스토리지 엔드포인트가 설정되어 수집을 실행할 수 있으면 `True` 를 반환한다."""
    return ObjectStore(settings).is_configured()


def require_storage(request: Request) -> None:
    """스토리지가 설정되지 않았으면 `StorageNotConfigured`(503)를 낸다. 수집 라우터 전체에 적용한다.

    접수한 뒤 모두 실패로 확정하는 것보다 요청 단계에서 거절해야 오케스트레이터가 다시 보낼 수 있다.
    """
    settings: Settings = request.app.state.settings
    if not storage_ready(settings):
        raise StorageNotConfigured(
            "오브젝트 스토리지가 설정되지 않았다. ARDP_S3_ENDPOINT 를 채운다"
        )
