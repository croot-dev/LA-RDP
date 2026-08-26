"""설정은 «이 폴더의» .env 하나에서 온다 (spec §5)."""

import pytest
from pydantic import ValidationError

from connector.config import Settings


def test_settings_read_required_values_from_env(monkeypatch):
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://u:p@localhost:5432/db")

    settings = Settings()

    assert settings.pg_dsn == "postgresql://u:p@localhost:5432/db"


def test_settings_without_dsn_refuses_to_start(monkeypatch):
    """기본값이 없는 것 = 없으면 안 뜬다. 조용히 뜨는 쪽이 더 나쁘다.

    `_env_file=None` 으로 실제 `.env` 를 안 본다 — 이 폴더에 실제 `.env` 가
    있으면(개발서버를 보게 설정해 둔 것일 수 있다) 그 파일의 `CONNECTOR_PG_DSN`
    이 여기서 값을 채워 버려 「없으면 안 뜬다」를 증명하지 못한다.
    """
    monkeypatch.delenv("CONNECTOR_PG_DSN", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_defaults_match_the_spec(monkeypatch):
    """코드에 박힌 숫자를 두지 않는다 — 기본값은 여기 한 곳에만 있다."""
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://u:p@localhost:5432/db")

    settings = Settings()

    assert settings.port == 8110
    assert settings.probe_warn_latency_ms == 1000
    assert settings.max_concurrent_scans == 4
    assert settings.scan_batch_size == 500
    assert settings.scan_flush_seconds == 5
    assert settings.scan_max_items == 200_000
    assert settings.scan_max_depth == 20
    assert settings.page_size_default == 10
    assert settings.page_size_max == 200


_BASE = {
    "pg_dsn": "postgresql://u:p@localhost:5432/db",
}


def test_zero_concurrent_scans_is_rejected():
    """0 이면 `asyncio.Semaphore(0)` 이 되어 모든 스캔이 `queued` 에서 멈춘다."""
    with pytest.raises(ValidationError):
        Settings(**_BASE, max_concurrent_scans=0)  # type: ignore[arg-type]


def test_zero_page_size_default_is_rejected():
    """0 이면 `math.ceil(total / 0)` 이 되어 모든 목록 요청이 500 이 된다."""
    with pytest.raises(ValidationError):
        Settings(**_BASE, page_size_default=0)  # type: ignore[arg-type]


def test_pool_max_below_min_is_rejected():
    """`pg_pool_max` 가 `pg_pool_min` 보다 작으면 asyncpg 가 풀을 못 만든다."""
    with pytest.raises(ValidationError):
        Settings(**_BASE, pg_pool_min=5, pg_pool_max=1)  # type: ignore[arg-type]


def test_page_size_max_below_default_is_rejected():
    """기본값으로 부른 요청이 상한을 넘겨 실패하는 상태를 막는다."""
    with pytest.raises(ValidationError):
        Settings(**_BASE, page_size_default=50, page_size_max=10)  # type: ignore[arg-type]
