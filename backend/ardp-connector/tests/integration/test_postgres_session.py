"""PostgreSQL 테이블을 CSV 로 내보냅니다.

테이블 하나가 CSV 파일 하나입니다. 분할하지 않습니다. 스캔이 이미
테이블 하나를 항목 하나로 조회했고, 분할하면 티켓 수가 요청 시점에
확정되지 않습니다.
"""

import contextlib
import io
from urllib.parse import urlparse

import asyncpg
import pytest

from src.drivers.postgres import PostgresConfig, PostgresDriver
from src.enums import RETRYABLE_ERROR_CODES, CollectErrorCode
from src.errors import CollectFailure

pytestmark = pytest.mark.asyncio


@contextlib.contextmanager
def _collecting(made: list[tuple[str, str, bytes]]):
    """검사용 팩토리. 드라이버가 연 이름과 role 과 쓴 바이트를 모은다."""

    def open_sink(name: str, *, role: str = "artifact"):
        @contextlib.asynccontextmanager
        async def one():
            buffer = io.BytesIO()
            yield buffer
            made.append((name, role, buffer.getvalue()))

        return one()

    yield open_sink


def _config_from(dsn: str) -> PostgresConfig:
    """DSN 을 커넥션 설정으로 옮긴다. 비밀번호는 여기에 없다(설정에 두지 않는다)."""
    parsed = urlparse(dsn)
    assert parsed.hostname and parsed.port and parsed.username
    return PostgresConfig(
        host=parsed.hostname,
        port=parsed.port,
        database=parsed.path.lstrip("/"),
        username=parsed.username,
        # 테스트 컨테이너는 SSL 을 안 쓴다
        is_ssl=False,
    )


def _password_from(dsn: str) -> str:
    parsed = urlparse(dsn)
    assert parsed.password
    return parsed.password


async def test_exporting_a_table_as_csv_with_a_header(pool, postgres_dsn):
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")
        await conn.execute("TRUNCATE ardp.people")
        await conn.execute("INSERT INTO ardp.people VALUES (1, 'kim'), (2, 'lee')")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, _password_from(postgres_dsn)) as session:
            await session.copy_all("ardp.people", open_sink)

    name, role, got = made[0]
    assert name == "ardp.people.csv"
    assert role == "primary"
    assert got.startswith(b"id,name\n")
    assert b"1,kim\n" in got
    assert b"2,lee\n" in got


async def test_a_missing_table_fails_with_a_code(pool, postgres_dsn):
    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, _password_from(postgres_dsn)) as session:
            with pytest.raises(CollectFailure) as caught:
                await session.copy_all("ardp.nope", open_sink)

    assert caught.value.code is CollectErrorCode.SOURCE_NOT_FOUND


async def test_a_materialized_view_can_be_collected(pool, postgres_dsn):
    """스캔이 내놓는 것을 수집도 받아야 합니다.

    walk 은 pg_class 를 보므로 구체화 뷰를 항목으로 내놓습니다.
    존재 확인이 information_schema.tables 를 쓰면 그 항목이 영구히
    source_not_found 로 죽고, 메시지는 테이블을 찾지 못했다고 말합니다.
    """
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")
        await conn.execute("DROP MATERIALIZED VIEW IF EXISTS ardp.people_mv")
        await conn.execute("CREATE MATERIALIZED VIEW ardp.people_mv AS SELECT * FROM ardp.people")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, _password_from(postgres_dsn)) as session:
            await session.copy_all("ardp.people_mv", open_sink)

    assert made[0][2].startswith(b"id,name\n")


async def test_a_failing_sink_surfaces_as_a_collect_failure(pool, postgres_dsn):
    """전송 도중 받는 쪽이 죽어도 CollectFailure 로 나옵니다.

    디스크가 차면 실제로 일어납니다. 여기서 분류가 안 붙은 예외가
    드라이버를 빠져나가면 워커가 그것을 unknown 으로도 못 적습니다.
    """

    class _Breaks:
        def write(self, data: bytes) -> object:
            raise OSError(28, "No space left on device")

    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)

    @contextlib.asynccontextmanager
    async def failing_sink(name: str, *, role: str = "artifact"):
        yield _Breaks()

    async with driver.open_session(config, _password_from(postgres_dsn)) as session:
        with pytest.raises(CollectFailure) as caught:
            await session.copy_all("ardp.people", failing_sink)

    assert caught.value.code is CollectErrorCode.DISK_FULL


async def test_the_session_still_works_after_a_failed_copy(pool, postgres_dsn):
    """실패한 뒤에도 같은 접속으로 다음 항목을 옮깁니다.

    워커가 항목마다 CollectFailure 를 잡고 세션을 계속 씁니다.
    """
    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    made: list[tuple[str, str, bytes]] = []

    with _collecting(made) as open_sink:
        async with driver.open_session(config, _password_from(postgres_dsn)) as session:
            with pytest.raises(CollectFailure):
                await session.copy_all("ardp.nope", open_sink)
            await session.copy_all("ardp.people", open_sink)

    assert made[-1][2].startswith(b"id,name\n")


async def test_the_session_refuses_the_next_item_after_the_sink_broke(pool, postgres_dsn):
    """받는 쪽이 죽으면 그 접속은 쓸 수 없습니다. 다음 항목을 이유와 함께 거절합니다.

    앞의 `..._after_a_failed_copy` 와는 다른 자리입니다. 그쪽은 카탈로그 확인에서
    끝나 접속을 아예 안 건드리지만, 이쪽은 COPY 가 시작된 뒤 실패합니다. asyncpg 는
    sink 의 예외를 보면 COPY 취소를 새 접속으로 보내고 그것이 끝나기를 기다리는데
    거기에 타임아웃이 없어서, 그 접속은 다음 조회에서도 close 에서도 멈춥니다.
    그래서 그 자리에서 끊습니다.

    **조용히 거절하면 안 됩니다.** 왜 이 접속이 없어졌는지가 메시지에 있어야
    하고, 이 항목 자체는 멀쩡하므로 재시도 대상이어야 합니다.
    """

    class _Breaks:
        def write(self, data: bytes) -> object:
            raise OSError(28, "No space left on device")

    async with pool.acquire() as conn:
        await conn.execute("CREATE TABLE IF NOT EXISTS ardp.people (id int, name text)")
        await conn.execute("TRUNCATE ardp.people")
        await conn.execute("INSERT INTO ardp.people VALUES (1, 'kim')")

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)
    made: list[tuple[str, str, bytes]] = []

    @contextlib.asynccontextmanager
    async def failing_sink(name: str, *, role: str = "artifact"):
        yield _Breaks()

    with _collecting(made) as open_sink:
        async with driver.open_session(config, _password_from(postgres_dsn)) as session:
            with pytest.raises(CollectFailure) as broke:
                await session.copy_all("ardp.people", failing_sink)
            with pytest.raises(CollectFailure) as refused:
                await session.copy_all("ardp.people", open_sink)

    assert broke.value.code is CollectErrorCode.DISK_FULL
    # 이 항목 자체는 아무 문제가 없다. 새 세션에서는 그대로 동작한다.
    assert refused.value.code in RETRYABLE_ERROR_CODES
    # 왜 없어졌는지가 메시지에 남는다.
    assert "No space left" in refused.value.message


async def test_a_hanging_catalog_lookup_is_a_failure_not_a_hang(pool, postgres_dsn, monkeypatch):
    """존재 확인은 짧은 질문이라 제한 시간을 겁니다. COPY 와 다른 점입니다.

    락 뒤에 걸린 원천에서 이 조회에 timeout 을 안 주면 `copy_all` 이 안 끝나고,
    그러면 `async with` 본문이 끝나지 않아 접속을 닫는 finally 도 실행되지 않습니다.
    워커 태스크 하나가 통째로 멈춥니다. 클레임 만료는 DB 행을 회수하지 그
    프로세스의 태스크를 회수하지 않습니다.

    `pg_sleep` 으로 실제로 느린 조회를 만듭니다. 가짜 구현이 아니라 실제 타임아웃이
    나는지 확인합니다. timeout 을 넘기지 않으면 이 테스트는 멈추지 않고 다른 코드로
    실패합니다(조회가 5초 뒤 None 을 돌려주므로 source_not_found).
    """
    real_fetchval = asyncpg.Connection.fetchval

    async def sleep_instead(self, *_args, **kwargs):
        return await real_fetchval(self, "SELECT pg_sleep(5)", timeout=kwargs.get("timeout"))

    monkeypatch.setattr(asyncpg.Connection, "fetchval", sleep_instead)

    driver = PostgresDriver()
    config = _config_from(postgres_dsn)

    made: list[tuple[str, str, bytes]] = []
    with _collecting(made) as open_sink:
        async with driver.open_session(
            config, _password_from(postgres_dsn), timeout_seconds=1
        ) as session:
            with pytest.raises(CollectFailure) as caught:
                await session.copy_all("ardp.people", open_sink)

    assert caught.value.code is CollectErrorCode.TIMEOUT
