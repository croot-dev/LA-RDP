"""패키저 설정이 루트 `.env` 의 공용 DB 키를 읽는지 확인한다."""

from __future__ import annotations

from ardp_packager.settings import PackagerSettings


def test_settings_read_the_shared_db_key(monkeypatch) -> None:
    monkeypatch.setenv("ARDP_PG_DSN", "postgresql://u:p@db:5432/ardp")
    monkeypatch.setenv("ARDP_S3_ENDPOINT", "http://s3")

    settings = PackagerSettings(_env_file=None)

    assert settings.pg_dsn == "postgresql://u:p@db:5432/ardp"
    assert settings.s3_bucket == "ardp"
    assert not hasattr(settings, "orchestrator_callback_url")
