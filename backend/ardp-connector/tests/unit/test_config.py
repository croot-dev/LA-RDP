"""공용 인프라 키는 루트와 같은 ARDP_ 이름이고, 나머지는 CONNECTOR_ 접두사다."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import Settings, _env_files


def test_settings_read_required_values_from_env(monkeypatch):
    monkeypatch.setenv("ARDP_PG_DSN", "postgresql://u:p@localhost:5432/db")

    settings = Settings()

    assert settings.pg_dsn == "postgresql://u:p@localhost:5432/db"


def test_settings_without_dsn_refuses_to_start(monkeypatch):
    """기본값이 없는 것 = 없으면 안 뜬다. 조용히 뜨는 쪽이 더 나쁘다.

    `_env_file=None` 으로 실제 `.env` 를 읽지 않는다. 루트나 이 폴더에 실제 `.env` 가
    있으면 그 파일의 `ARDP_PG_DSN` 이 여기서 값을 채워 버려서, 값이 없으면
    기동하지 않는다는 것을 증명하지 못한다.
    """
    monkeypatch.delenv("ARDP_PG_DSN", raising=False)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_settings_defaults_match_the_spec(monkeypatch):
    """코드에 박힌 숫자를 두지 않는다. 기본값은 여기 한 곳에만 있다."""
    monkeypatch.setenv("ARDP_PG_DSN", "postgresql://u:p@localhost:5432/db")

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


def test_per_connection_limit_cannot_exceed_the_global_one(monkeypatch):
    """커넥션당 상한이 전체보다 크면 그 값이 아무 일도 하지 않습니다.

    선언은 됐는데 바꿔도 변화가 없는 설정이 됩니다. 그런 설정은 운영자가
    자기가 아무것도 안 바꿨다는 것을 모르게 만듭니다.
    """
    monkeypatch.setenv("ARDP_PG_DSN", "postgresql://x:y@127.0.0.1:5432/z")
    monkeypatch.setenv("ARDP_CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS", "4")
    monkeypatch.setenv("ARDP_CONNECTOR_COLLECT_MAX_TRANSFERS_PER_CONNECTION", "8")

    with pytest.raises(ValidationError, match="MAX_TRANSFERS_PER_CONNECTION"):
        Settings()


def test_claim_refresh_must_be_shorter_than_requeue(monkeypatch):
    """갱신 주기가 회수 시간보다 길면 살아 있는 워커가 회수됩니다.

    그러면 오래 걸리는 파일이 전부 중복 전송됩니다.
    """
    monkeypatch.setenv("ARDP_PG_DSN", "postgresql://x:y@127.0.0.1:5432/z")
    monkeypatch.setenv("ARDP_CONNECTOR_COLLECT_CLAIM_REFRESH_SECONDS", "600")
    monkeypatch.setenv("ARDP_CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES", "5")

    with pytest.raises(ValidationError, match="CLAIM_REFRESH_SECONDS"):
        Settings()


def test_collect_defaults_match_the_design(monkeypatch):
    """기본값이 설계문서 11장과 같은지 봅니다."""
    monkeypatch.setenv("ARDP_PG_DSN", "postgresql://x:y@127.0.0.1:5432/z")

    s = Settings()

    assert s.collect_max_concurrent_transfers == 8
    assert s.collect_max_transfers_per_connection == 2
    assert s.collect_max_retries == 2
    assert s.collect_retry_delay_seconds == 5
    assert s.collect_requeue_after_minutes == 5
    assert s.collect_claim_refresh_seconds == 60
    assert s.s3_region == "us-east-1"


def test_a_shallow_install_reads_only_the_working_directory_env():
    """컨테이너에서는 `/app/src/config.py` 라 저장소 루트가 없다.

    2026-09-03 개발서버에서 `parents[4]` 가 IndexError 로 기동을 막았다. 위로 올라갈
    곳이 없으면 루트 `.env` 를 건너뛰고 작업 디렉터리의 `.env` 만 읽어야 한다.
    """
    assert _env_files(Path("/app/src/config.py")) == (".env",)


def test_a_source_checkout_reads_the_repo_root_env_first():
    """소스 체크아웃에서는 저장소 루트의 `.env` 를 먼저 읽고 이 폴더의 `.env` 가 덮어쓴다."""
    here = Path("/repo/backend/ardp-connector/src/config.py")

    files = _env_files(here)

    # Windows 는 resolve() 가 드라이브를 붙이므로 같은 방식으로 계산한 값과 비교한다.
    assert files == (here.resolve().parents[3] / ".env", ".env")
    assert files[0].parent.name == "repo"


def test_jira_download_ext_defaults_to_images(monkeypatch):
    """기본은 그림만 받는다. 키를 비워 두어도 기본값이다. 빈 목록이면 아무것도 안 받는다."""
    assert Settings(**_BASE, _env_file=None).jira_download_attachment_ext == "png,jpg,jpeg"  # type: ignore[arg-type]
    monkeypatch.setenv("ARDP_CONNECTOR_JIRA_DOWNLOAD_ATTACHMENT_EXT", " ")
    blank = Settings(**_BASE, _env_file=None)  # type: ignore[arg-type]
    assert blank.jira_download_attachment_ext == "png,jpg,jpeg"


def test_jira_save_raw_is_off_unless_turned_on(monkeypatch):
    assert Settings(**_BASE, _env_file=None).jira_save_raw is False  # type: ignore[arg-type]
    monkeypatch.setenv("ARDP_CONNECTOR_JIRA_SAVE_RAW", "true")
    assert Settings(**_BASE, _env_file=None).jira_save_raw is True  # type: ignore[arg-type]
