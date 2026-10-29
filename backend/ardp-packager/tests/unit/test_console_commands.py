"""`python -m src doctor · demo` 가 의존 대상을 항목별로 알리는지 확인한다."""

from __future__ import annotations

import importlib

from ardp_packager.settings import PackagerSettings

cli = importlib.import_module("ardp_packager.__main__")


def _settings() -> PackagerSettings:
    return PackagerSettings(
        pg_dsn="postgresql://u@db.test:5432/ardp", s3_endpoint="http://s3.test", _env_file=None
    )


class _Store:
    def __init__(self, **kwargs) -> None:
        pass

    def start_multipart(self, uri: str) -> str:
        return "upload-1"

    def abort_multipart(self, uri: str, upload_id: str) -> None:
        pass


def _with(monkeypatch, database) -> None:
    monkeypatch.setattr(cli, "PackagerSettings", _settings)
    monkeypatch.setattr(cli, "Database", database)
    monkeypatch.setattr(cli, "S3Storage", _Store)


def test_demo_builds_a_pack_without_db_or_s3(capsys) -> None:
    assert cli.demo() == 0

    out = capsys.readouterr().out
    assert "data/extract/raw-demo/" in out and "data/raw/" not in out
    assert "81_20261013100000.tar.gz" in out
    assert "manifest.json" in out and "checksums.txt" in out


def test_doctor_passes_when_everything_answers(monkeypatch, capsys) -> None:
    class Healthy:
        def __init__(self, dsn: str) -> None:
            pass

        def missing_columns(self) -> list[str]:
            return []

    _with(monkeypatch, Healthy)

    assert cli.doctor() == 0
    assert "설 수 있다" in capsys.readouterr().out


def test_doctor_names_a_db_failure(monkeypatch, capsys) -> None:
    class Broken:
        def __init__(self, dsn: str) -> None:
            pass

        def missing_columns(self) -> list[str]:
            raise OSError("연결 거부")

    _with(monkeypatch, Broken)

    assert cli.doctor() == 1
    out = capsys.readouterr().out
    assert "DB 접속" in out and "연결 거부" in out and "S3 멀티파트" in out


def test_doctor_lists_missing_columns(monkeypatch, capsys) -> None:
    class Drifted:
        def __init__(self, dsn: str) -> None:
            pass

        def missing_columns(self) -> list[str]:
            return ["orc_run.status_msg"]

    _with(monkeypatch, Drifted)

    assert cli.doctor() == 1
    assert "orc_run.status_msg" in capsys.readouterr().out
