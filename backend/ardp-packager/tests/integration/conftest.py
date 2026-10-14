"""로컬 통합 테스트. 실제 Postgres 와 SeaweedFS 를 쓰고, 없으면 skip 한다.

오케스트레이터 테이블은 오케스트레이터의 실제 DDL 파일로 만든다. 직접 쓴 DDL 은 실제 테이블과
달라져도 통과하기 때문이다(설계서 §6.3). 제품 코드는 이 파일들을 읽지 않는다.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import pytest
from psycopg.rows import dict_row
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parents[2]
_BACKEND = _ROOT.parent
_ORCHESTRATOR_SCHEMA = _BACKEND / "ardp-app-orchestrator" / "schema" / "ddl"
_CONNECTOR_SCHEMA = _BACKEND / "ardp-connector" / "schema"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

#: 커넥터 마이그레이션 기록 테이블. 커넥터 DDL 이 이 테이블에 COMMENT 를 걸어서 먼저 만든다.
#: 오케스트레이터 통합 테스트 conftest 의 `_CONNECTOR_BOOTSTRAP` 과 같은 내용이다.
_CONNECTOR_BOOTSTRAP = """
CREATE SCHEMA IF NOT EXISTS ardp;
CREATE TABLE IF NOT EXISTS ardp.con_migrations (
    filename    text        PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
"""


class _TestSettings(BaseSettings):
    """테스트가 쓸 DB · S3 주소. 서비스 설정이 아니라서 `.env.test` 를 읽는다."""

    model_config = SettingsConfigDict(
        env_prefix="ARDP_", env_file=_ROOT / ".env.test", extra="ignore"
    )

    test_pg_dsn: str | None = None
    test_s3_endpoint: str | None = None


def _sql_files(folder: Path) -> list[Path]:
    found = sorted(p for p in folder.iterdir() if p.suffix == ".sql") if folder.is_dir() else []
    if not found:
        raise RuntimeError(f"DDL 이 없다: {folder}")
    return found


@pytest.fixture(scope="session")
def test_settings() -> _TestSettings:
    return _TestSettings()


@pytest.fixture(scope="session")
def postgres_dsn(test_settings: _TestSettings) -> str:
    dsn = test_settings.test_pg_dsn
    if not dsn:
        pytest.skip("ARDP_TEST_PG_DSN 이 없다. backend/ardp-packager/.env.test 를 확인한다")
    if urlparse(dsn).hostname not in _LOCAL_HOSTS:
        raise RuntimeError(f"로컬이 아닌 DB 는 거부한다. DROP SCHEMA 를 실행하기 때문이다: {dsn}")
    try:
        psycopg.connect(dsn, connect_timeout=3).close()
    except psycopg.Error as exc:
        pytest.skip(f"테스트 DB 에 접속할 수 없다 ({type(exc).__name__}). .env.test 주석 참고")
    return dsn


@pytest.fixture()
def db(postgres_dsn: str) -> Iterator[psycopg.Connection]:
    """빈 스키마에 커넥터와 오케스트레이터의 실제 DDL 을 적용한 연결. autocommit 이다."""
    conn = psycopg.connect(postgres_dsn, row_factory=dict_row, autocommit=True)
    try:
        conn.execute("DROP SCHEMA IF EXISTS ardp CASCADE")
        conn.execute(_CONNECTOR_BOOTSTRAP)
        for path in _sql_files(_CONNECTOR_SCHEMA) + _sql_files(_ORCHESTRATOR_SCHEMA):
            conn.execute(path.read_text(encoding="utf-8"))
        yield conn
    finally:
        conn.close()


@pytest.fixture()
def make_job(db):
    def _make(title: str = "통합 테스트 Job") -> int:
        row = db.execute(
            "INSERT INTO ardp.orc_job (title, status) VALUES (%s, 'RUNNING') RETURNING job_id",
            (title,),
        ).fetchone()
        return int(row["job_id"])

    return _make


@pytest.fixture()
def make_run(db):
    """run 시도 한 줄을 놓는다. 모듈은 카탈로그(ddl/008)의 이름으로 찾는다."""

    def _make(
        job_id: int,
        component_nm: str,
        module_nm: str,
        run_id: str,
        *,
        status: str,
        attempt_seq: int = 1,
        output_uri: str | None = None,
        status_msg: str | None = None,
    ) -> str:
        module = db.execute(
            "SELECT m.module_id FROM ardp.orc_component_module m"
            " JOIN ardp.orc_component c ON c.component_id = m.component_id"
            " WHERE c.component_nm = %s AND m.module_nm = %s",
            (component_nm, module_nm),
        ).fetchone()
        assert module, f"카탈로그에 {component_nm}/{module_nm} 이 없다"
        db.execute(
            "INSERT INTO ardp.orc_run"
            " (run_id, attempt_seq, job_id, module_id, run_type, input_uri, status,"
            "  output_uri, status_msg, requested_at, completed_at)"
            " VALUES (%s, %s, %s, %s, '1-file', %s, %s, %s, %s, now(), now())",
            (
                run_id,
                attempt_seq,
                job_id,
                int(module["module_id"]),
                f"/upload/{run_id}.pdf",
                status,
                output_uri,
                status_msg,
            ),
        )
        return run_id

    return _make


@pytest.fixture()
def link(db):
    """부모 run 1번 시도에서 자식 run 의 한 시도로 엣지를 놓는다."""

    def _link(job_id: int, parent: str, child: str, child_attempt_seq: int = 1) -> None:
        db.execute(
            "INSERT INTO ardp.orc_run_edge"
            " (job_id, parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq,"
            "  input_uri)"
            " VALUES (%s, %s, 1, %s, %s, %s)",
            (job_id, parent, child, child_attempt_seq, f"s3://ardp/job/{job_id}/{parent}"),
        )

    return _link
