"""통합 테스트는 실제 Postgres 위에서 실행된다.

저장소를 가짜 구현으로 두면, 통과했다는 사실이 그 가짜가 그렇게 동작한다는 것밖에
뜻하지 않는다.
그 애매함을 없애는 것이 여기서 치르는 값이다.

── Postgres 를 어디에서 구하나 ─────────────────────────────────────
둘 다 받는다. Docker 가 있으면 아무것도 안 해도 되고, 없으면 이미 떠 있는
DB 를 가리키면 된다.

    CONNECTOR_TEST_PG_DSN 이 있다   → 그 DB 를 쓴다 (Docker 불필요)
    없다                            → testcontainers 로 띄운다

**값의 출처는 `.env.test`(이 폴더 루트, 커밋됨)이고, 셸 환경변수가 있으면
그것이 덮어쓴다.** 그래서 저장소를 새로 받은 사람도 아무것도 export 하지 않고
`make up && make test` 로 바로 돌아간다.

**전용 DB 여야 한다.** 아래 `pool` 픽스처가 `DROP SCHEMA ardp CASCADE` 를
실행한다. 팀 데이터가 있는 DB 를 가리키면 그것을 지운다. 그래서 `postgres_dsn`
은 DSN 을 쓰기 전에 **로컬 호스트인지부터 확인한다.** 개발서버 같은 원격 DSN 을
실수로 넣으면 테스트를 시작하지도 않는다 (아래 `_require_local`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from urllib.parse import urlparse

import asyncpg
import pytest
import pytest_asyncio
from pydantic_settings import BaseSettings, SettingsConfigDict

from connector.config import Settings
from connector.db import create_pool
from connector.migrate import apply_all

_DSN_ENV = "CONNECTOR_TEST_PG_DSN"

#: 오케스트레이터의 접속 정보 사본 표다. 남의 표라 우리 마이그레이션에는 없고,
#: 커넥터가 읽는 컬럼만 픽스처로 만든다 (설계문서 0002 13장). 실제 표와
#: 컬럼이 어긋나는지는 계약 테스트의 몫이고 아직 없다.
JOB_CONNECTION_DDL = """
CREATE TABLE IF NOT EXISTS ardp.orc_job_connection (
    job_connection_id  bigserial PRIMARY KEY,
    job_id             bigint    NOT NULL,
    role               text      NOT NULL,
    connection_nm      text      NOT NULL,
    connection_type    text      NOT NULL,
    config             jsonb     NOT NULL,
    secret             text
)
"""

#: 지금은 이 셋만 명백한 테스트용으로 본다. testcontainers 가 내주는 주소도
#: 도커가 로컬 포트에 매핑한 것이라 언제나 이 안에 들어오므로 따로 처리할 필요가 없다.
#: 원격 테스트 DB 가 필요해지면 그때 넓힌다. 지금은 좁게 막는다.
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _masked(dsn: str) -> str:
    """실패 메시지에 DSN 을 보이되 비밀번호는 지운다."""
    parsed = urlparse(dsn)
    netloc = parsed.hostname or ""
    if parsed.port:
        netloc = f"{netloc}:{parsed.port}"
    if parsed.username:
        netloc = f"{parsed.username}:***@{netloc}"
    return f"{parsed.scheme}://{netloc}{parsed.path}"


def _require_local(dsn: str) -> str:
    """로컬이 아닌 호스트면 테스트를 시작하지도 않는다.

    `pool` 픽스처가 이 DSN 으로 `DROP SCHEMA ardp CASCADE` 를 돌린다. 개발서버나
    팀 공용 DB 를 한 번 잘못 지정하는 것만으로 그 데이터가 확인도 경고도 없이
    사라진다. 그래서 쓰기 전에 여기서 막는다.
    """
    host = urlparse(dsn).hostname
    if host in _LOCAL_HOSTS:
        return dsn

    raise RuntimeError(
        f"{_DSN_ENV} 가 로컬이 아닌 호스트를 가리켜서 거부했다: {_masked(dsn)}\n"
        f"테스트는 로컬 DB(localhost · 127.0.0.1 · ::1)나 testcontainers 가 띄운 것만 쓴다.\n"
        f"`pool` 픽스처가 이 DSN 으로 `DROP SCHEMA ardp CASCADE` 를 돌리기 때문이다.\n"
        f"이대로 두면 개발서버나 팀 공용 DB 를 실수로 지웠을 것이다.\n"
        f"해결 방법은 이렇다. 로컬에 전용 Postgres 를 띄우고(`make up`) {_DSN_ENV} 를\n"
        f"그 주소로 맞춘다. 원격 테스트 DB 가 정말 필요해지면 이 검사(_LOCAL_HOSTS)를 넓힌다."
    )


class _TestDbSettings(BaseSettings):
    """`CONNECTOR_TEST_PG_DSN` 하나만을 위한 설정이다.

    **`os.environ` 금지 규칙의 대상이 아니다.** 그 규칙은 서비스가 읽는 설정을
    한 곳으로 모으는 것이고(`src/connector/config.py`), 이것은 테스트가 어느
    DB 를 쓸 것인가라는 테스트 실행 환경의 문제다. 아키텍처 검사도 `src/` 만
    훑는다.

    `env_file` 을 `__file__` 기준으로 잡는 이유는 이렇다. pytest 를 어느 위치에서
    돌리든 `.env.test` 를 항상 같은 파일로 찾아야 한다.
    """

    model_config = SettingsConfigDict(
        env_prefix="CONNECTOR_",
        env_file=Path(__file__).resolve().parent.parent / ".env.test",
        extra="ignore",
    )

    test_pg_dsn: str | None = None


@pytest.fixture(scope="session")
def postgres_dsn() -> Iterator[str]:
    given = _TestDbSettings().test_pg_dsn
    if given:
        yield _require_local(given)
        return

    # Docker 가 없으면 여기서 명확하게 실패한다. 원인을 헤매지 않게 하기 위해서다.
    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            f"{_DSN_ENV} 가 없고 testcontainers 도 없다. 둘 중 하나가 필요하다"
        ) from exc

    # **여기서 명확하게 실패하는 것이 이 블록의 일이다.** 감싸지 않으면 testcontainers 의
    # 예외가 픽스처 깊은 곳에서 터져 통합 테스트 전부가 한 무더기 ERROR 로 나오고,
    # 그것은 환경 문제라 원래 그렇다는 것처럼 읽힌다. 실제로 그렇게 읽혀서 한 라운드가
    # 통합 테스트를 실행하지 않은 채 닫힐 뻔했다. 무엇을 하면 되는지까지 안내한다.
    try:
        # testcontainers 가 내준 주소는 검사하지 않는다. 도커가 그때그때 로컬
        # 포트에 매핑해 만든 것이라 무조건 안전하다. 여기서도 검사하면 그 결과가
        # 이 블록의 except 에 잡혀서 Postgres 가 필요한데 둘 다 없다는 메시지로 잘못
        # 둔갑한다.
        with PostgresContainer("postgres:16-alpine", driver=None) as container:
            yield container.get_connection_url()
    except Exception as exc:
        raise RuntimeError(
            f"통합 테스트에 Postgres 가 필요한데 둘 다 없다.\n"
            f"  1) {_DSN_ENV} 를 이미 떠 있는 전용 DB 로 지정하거나\n"
            f"  2) Docker 데몬이 이 셸에서 닿게 한다\n"
            f"원인: {type(exc).__name__}: {exc}"
        ) from exc


@pytest.fixture()
def settings(postgres_dsn: str) -> Settings:
    """`.env` 를 읽지 않는다. 루트 `.env` 의 개발서버 스토리지 값이 흘러들면
    테스트가 실제 스토리지에 붙는다.
    """
    return Settings(pg_dsn=postgres_dsn, _env_file=None)


@pytest_asyncio.fixture()
async def pool(settings: Settings) -> AsyncIterator[asyncpg.Pool]:
    """스키마를 매 테스트마다 새로 만든다. 테스트끼리 행을 물려주지 않는다."""
    created = await create_pool(settings)
    async with created.acquire() as conn:
        await conn.execute("DROP SCHEMA IF EXISTS ardp CASCADE")
    await apply_all(created)
    async with created.acquire() as conn:
        await conn.execute(JOB_CONNECTION_DDL)
    try:
        yield created
    finally:
        # 테스트가 스스로 닫았을 수 있다 (/ready 의 503 경로).
        # 두 번 닫는 것을 오류로 만들면 픽스처가 테스트를 제약한다.
        if not created.is_closing():
            await created.close()
