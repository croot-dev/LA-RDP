"""요청에서 서비스를 꺼낸다. 조립은 app.py 가 하고 여기는 «꺼내기»만 한다."""

from __future__ import annotations

from fastapi import Request

from connector.config import Settings
from connector.repositories.connections import ConnectionRepository
from connector.repositories.scans import ScanRepository
from connector.services.connections import ConnectionService
from connector.services.scans import ScanService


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
