"""요청에서 서비스를 꺼낸다. 조립은 app.py 가 하고 여기서는 꺼내기만 한다."""

from __future__ import annotations

from fastapi import Depends, Request

from connector.config import Settings
from connector.errors import StorageNotConfigured
from connector.repositories.collections import CollectionRepository
from connector.repositories.connections import ConnectionRepository
from connector.repositories.scans import ScanRepository
from connector.services.collections import CollectRunner
from connector.services.connections import ConnectionService
from connector.services.scans import ScanService
from connector.storage import ObjectStore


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


def get_collection_repository(request: Request) -> CollectionRepository:
    return CollectionRepository(request.app.state.pool)


def get_object_store(request: Request) -> ObjectStore:
    """어댑터는 상태가 없다. 클라이언트를 처음 쓸 때 만들고, 요청마다 새로 만들어도 된다."""
    settings: Settings = request.app.state.settings
    return ObjectStore(settings)


def get_collect_runner(request: Request) -> CollectRunner | None:
    """lifespan 이 등록해 둔 러너다. 없으면 접수만 되고 실행이 시작되지 않는다.

    `get_scan_service` 가 `runner` 를 꺼내는 방식과 같다. lifespan 없이 앱을
    만든 자리에서도 라우트가 서야 한다.
    """
    runner: CollectRunner | None = getattr(request.app.state, "collect_runner", None)
    return runner


def require_storage(
    store: ObjectStore = Depends(get_object_store),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> None:
    """수집 라우트 전체에 한 번 건다. 라우트마다 if 를 두면 하나를 빠뜨린다.

    스토리지가 없으면 옮길 곳이 없다. 접수해 두고 나중에 전부 실패하는 것보다
    받지 않는 편이 정직하다 (설계문서 0002 4장).
    """
    if not store.is_configured():
        raise StorageNotConfigured(
            "오브젝트 스토리지가 설정되지 않았다. CONNECTOR_S3_ENDPOINT 를 채운다"
        )
