"""통합 테스트는 «실제» Postgres 위에서 돈다.

Job 등록은 거의 전부가 SQL 이다 — 접속 정보 사본을 굳히고, 커넥터의 스캔을 조인해
대상을 펼치고, `run_id` 를 DB 가 계산한다. 가짜 저장소로 검사하면 그 가짜가 그렇게
동작한다는 것밖에 뜻하지 않는다.

── 커넥터 테이블은 «커넥터의» DDL 로 만든다 ─────────────────────────
등록 SQL 이 `ardp.scans` · `ardp.scan_items` · `ardp.connections` 를 조인한다.
비슷한 표를 손으로 만들어 두면 저쪽이 컬럼을 바꿔도 이 검사는 계속 초록이고,
**그것이 바로 DB 를 공유하기로 하면서 우리가 진 위험이다.** 그래서 커넥터의 실제
DDL 파일을 그대로 적용한다. 파일이 없으면 시끄럽게 멈춘다 — 조용히 넘어가면
검사가 자기 자신만 확인하게 된다.

── DB 가 없으면 실패가 아니라 skip ──────────────────────────────────
`make check` 의 `test-orchestrator` 가 이 폴더를 통째로 돌린다. 실패로 두면 도커
없이 작업하는 사람의 `make check` 가 항상 빨갛고, 그러면 그 사람은 이 파일을 지운다
(루트 CLAUDE.md 6장의 계약 검사와 같은 판단이다).

⚠️ **전용 DB 여야 한다.** 아래 `db` 픽스처가 `DROP SCHEMA ardp CASCADE` 를 돌린다.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

import psycopg
import pytest
from psycopg.rows import dict_row
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parent.parent

#: 규칙 9 로 소스 루트는 전원 `src` 라 그 이름으로는 import 하지 않는다 (test_06).
#: 루트 아키텍처 검사의 `load()` 와 같은 방식 — 배포 이름에서 딴 별칭으로
#: 패키지를 등록해 테스트가 이름으로 부를 수 있게 한다 (tests/conftest.py 와 동일).
ALIAS = "ardp_app_orchestrator"

if ALIAS not in sys.modules:
    from importlib.util import module_from_spec, spec_from_file_location

    _spec = spec_from_file_location(
        ALIAS, _ROOT / "src" / "__init__.py", submodule_search_locations=[str(_ROOT / "src")]
    )
    assert _spec and _spec.loader, f"패키지를 열 수 없다: {_ROOT / 'src'}"
    _package = module_from_spec(_spec)
    sys.modules[ALIAS] = _package
    _spec.loader.exec_module(_package)

_DSN_ENV = "ARDP_TEST_PG_DSN"

#: 도커가 로컬 포트에 매핑한 주소도 언제나 이 안에 들어온다. 원격 테스트 DB 가
#: 필요해지면 그때 넓힌다. 지금은 좁게 막는다.
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

_ORCHESTRATOR_SCHEMA = _ROOT / "schema" / "ddl"
#: **남의 DDL 이다.** 우리 마이그레이션에 복사하지 않는다 — 복사하면 두 벌이 되고,
#: 저쪽이 고쳐도 우리 쪽은 안 따라간다.
_CONNECTOR_SCHEMA = _ROOT.parent / "ardp-connector-v2" / "src" / "connector" / "schema"


class _TestDbSettings(BaseSettings):
    """`ARDP_TEST_PG_DSN` 하나만을 위한 설정.

    **`os.environ` 금지 규칙의 대상이 아니다.** 그 규칙은 서비스가 읽는 설정을 한
    곳으로 모으는 것이고, 이것은 「테스트가 어느 DB 를 쓸 것인가」다.

    `env_file` 을 `__file__` 기준으로 잡는 이유는 pytest 를 어디에서 돌리든 같은
    파일을 찾아야 하기 때문이다.
    """

    model_config = SettingsConfigDict(
        env_prefix="ARDP_",
        env_file=_ROOT / ".env.test",
        extra="ignore",
    )

    test_pg_dsn: str | None = None


def _require_local(dsn: str) -> str:
    """로컬이 아닌 호스트면 테스트를 시작하지도 않는다.

    `db` 픽스처가 이 DSN 으로 `DROP SCHEMA ardp CASCADE` 를 돌린다. 개발서버를 한 번
    잘못 지정하는 것만으로 팀 데이터가 확인도 경고도 없이 사라진다.
    """
    host = urlparse(dsn).hostname
    if host in _LOCAL_HOSTS:
        return dsn
    raise RuntimeError(
        f"{_DSN_ENV} 가 로컬이 아닌 호스트를 가리켜서 거부했다: {host}\n"
        f"이 픽스처는 그 DB 에 DROP SCHEMA ardp CASCADE 를 돌린다.\n"
        f"로컬에 전용 Postgres 를 띄우고(`docker compose up -d postgres`) 주소를 맞춘다."
    )


def _sql_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        raise RuntimeError(f"DDL 폴더가 없다: {folder}")
    found = sorted(p for p in folder.iterdir() if p.suffix == ".sql")
    if not found:
        raise RuntimeError(f"DDL 이 없다: {folder}")
    return found


@pytest.fixture(scope="session")
def postgres_dsn() -> str:
    given = _TestDbSettings().test_pg_dsn
    if not given:
        pytest.skip(f"{_DSN_ENV} 가 없다 — .env.test 를 보거나 전용 DB 를 지정한다")

    dsn = _require_local(given)
    try:
        psycopg.connect(dsn, connect_timeout=3).close()
    except psycopg.Error as exc:
        pytest.skip(
            f"테스트 DB 에 못 닿는다 ({type(exc).__name__}) — `docker compose up -d postgres`"
        )
    return dsn


@pytest.fixture()
def db(postgres_dsn: str) -> Iterator[psycopg.Connection]:
    """빈 스키마에 두 컴포넌트의 DDL 을 얹은 연결.

    커넥터 것을 «먼저» 얹는다. 순서 자체에 의존은 없지만, 우리 등록 SQL 이 저쪽
    테이블을 조인하므로 읽는 순서와 같게 두어 읽기 쉽게 한다.
    """
    conn = psycopg.connect(postgres_dsn, row_factory=dict_row, autocommit=False)
    try:
        conn.execute("DROP SCHEMA IF EXISTS ardp CASCADE")
        for path in _sql_files(_CONNECTOR_SCHEMA) + _sql_files(_ORCHESTRATOR_SCHEMA):
            conn.execute(path.read_text(encoding="utf-8"))
        conn.commit()
        yield conn
    finally:
        conn.close()
