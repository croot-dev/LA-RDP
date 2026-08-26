"""PostgreSQL probe — 붙는가, 그리고 그 스키마가 되는가."""

from __future__ import annotations

from urllib.parse import urlparse

import asyncpg
import pytest

from connector.drivers.postgres import PostgresConfig, PostgresDriver


@pytest.fixture()
def pg_config(postgres_dsn: str) -> tuple[PostgresConfig, str]:
    parsed = urlparse(postgres_dsn)
    assert parsed.hostname and parsed.port and parsed.username and parsed.password
    config = PostgresConfig(
        host=parsed.hostname,
        port=parsed.port,
        database=parsed.path.lstrip("/"),
        username=parsed.username,
        # 테스트 컨테이너는 SSL 을 안 쓴다
        is_ssl=False,
    )
    return config, parsed.password


async def test_probe_reaches_a_live_database(pg_config):
    config, password = pg_config

    result = await PostgresDriver().probe(config, password)

    assert result.connected is True


async def test_a_wrong_password_is_not_connected(pg_config):
    config, _ = pg_config

    result = await PostgresDriver().probe(config, "틀린비밀번호")

    assert result.connected is False
    assert result.detail


async def test_probing_without_a_schema_does_not_look_at_any_schema(pg_config, monkeypatch):
    """**스키마를 안 받았으면 스키마를 보지 않는다.**

    커넥션에는 스키마가 없다. 여기서 `public` 을 대신 확인하면, public 이 없거나
    그 계정에 안 보이는 DB 가 「못 닿는다」로 보고된다 — 붙는 데 아무 문제가
    없는데도. 화면은 그것을 「접속 정보가 틀렸다」로 읽고 비밀번호를 다시 넣는다.

    information_schema 를 «부르기만 해도» 실패하게 만들어서, 안 부르는 것을 본다.
    """
    config, password = pg_config
    real_fetchval = asyncpg.Connection.fetchval
    schema_queries: list[str] = []

    async def watch(self, query, *args, **kwargs):
        if "information_schema" in query:
            schema_queries.append(query)
        return await real_fetchval(self, query, *args, **kwargs)

    monkeypatch.setattr(asyncpg.Connection, "fetchval", watch)

    result = await PostgresDriver().probe(config, password)

    assert result.connected is True
    assert result.path_checked is False
    assert schema_queries == [], f"스키마를 안 받았는데 조회했다: {schema_queries}"


async def test_probing_a_missing_schema_fails_even_though_login_works(pg_config):
    """연결 테스트는 두 층이다 — 붙는가, 그리고 «이 스키마»가 되는가."""
    config, password = pg_config

    result = await PostgresDriver().probe(config, password, path="없는스키마")

    assert result.connected is False
    assert result.path_checked is True


async def test_a_successful_probe_is_reported_as_ok(pg_config):
    config, password = pg_config

    result = await PostgresDriver().probe(config, password)

    assert result.code == "ok"


async def test_a_wrong_password_is_reported_as_auth_failed(pg_config):
    """FTP 와 «같은» code 를 낸다. 화면은 유형을 몰라도 같은 안내를 고를 수 있다."""
    config, _ = pg_config

    result = await PostgresDriver().probe(config, "틀린비밀번호")

    assert result.connected is False
    assert result.code == "auth_failed"


async def test_a_missing_database_is_reported_as_database_not_found(pg_config):
    """**경로 문제와 다른 code 다.** 고쳐야 하는 입력칸이 database 이지 경로가 아니다."""
    config, password = pg_config

    result = await PostgresDriver().probe(
        config.model_copy(update={"database": "없는DB"}), password
    )

    assert result.connected is False
    assert result.code == "database_not_found"


async def test_a_missing_schema_is_reported_as_path_not_found(pg_config):
    config, password = pg_config

    result = await PostgresDriver().probe(config, password, path="없는스키마")

    assert result.connected is False
    assert result.code == "path_not_found"


async def test_a_closed_port_is_reported_as_unreachable(pg_config):
    config, password = pg_config

    result = await PostgresDriver().probe(config.model_copy(update={"port": 1}), password)

    assert result.connected is False
    assert result.code == "unreachable"


async def test_a_query_failure_after_connecting_is_reported_as_unknown(pg_config, monkeypatch):
    """**모르는 것을 안다고 하지 않는다.**

    붙은 «뒤» 권한 거부로 깨지는 것은 위 다섯 중 어느 것도 아니다. 여기서 억지로
    auth_failed 로 몰면 화면은 「아이디와 비밀번호를 확인하세요」라고 안내하고,
    사용자는 멀쩡한 비밀번호를 몇 번이고 다시 넣는다.
    """
    config, password = pg_config

    async def refuse(self, *args, **kwargs):
        raise asyncpg.exceptions.InsufficientPrivilegeError("permission denied")

    monkeypatch.setattr(asyncpg.Connection, "fetchval", refuse)

    result = await PostgresDriver().probe(config, password, path="ardp")

    assert result.connected is False
    assert result.code == "unknown"


async def test_a_query_failure_after_connecting_is_a_result_not_an_exception(
    pg_config, monkeypatch
):
    """**붙은 «뒤»에 깨지는 것도 「결과」다** (spec 10장).

    권한 거부 · 중간에 끊긴 연결 · statement timeout — 전부 `connect()` 를 지난
    «뒤»에 일어난다. 여기서 예외가 새면 라우트가 맨 500 을 내고, 그것은
    「못 닿아도 200」이라는 계약을 정면으로 어긴다.

    기존 셋(깨끗이 붙는다 · connect 에서 실패한다 · 스키마가 없다)은
    이 자리를 지나가지 않는다.
    """
    config, password = pg_config
    closed = False

    async def refuse(self, *args, **kwargs):
        raise asyncpg.exceptions.InsufficientPrivilegeError("permission denied")

    real_close = asyncpg.Connection.close

    async def record_close(self, *args, **kwargs):
        nonlocal closed
        closed = True
        return await real_close(self, *args, **kwargs)

    monkeypatch.setattr(asyncpg.Connection, "fetchval", refuse)
    monkeypatch.setattr(asyncpg.Connection, "close", record_close)

    result = await PostgresDriver().probe(config, password)

    assert result.connected is False
    assert "InsufficientPrivilegeError" in result.detail
    # 결과로 바꿔 놓고 연결을 안 닫으면 그것도 사고다.
    assert closed, "실패 경로에서 연결을 안 닫았다"


async def test_a_slow_query_is_reported_as_timeout(pg_config, monkeypatch):
    """**느린 것은 「모른다」가 아니다.**

    락 뒤에 걸린 원천은 붙기는 붙고 조회에서 매달린다. 그것을 unknown 으로 내면
    화면이 detail 을 그대로 보여주고, 운영자는 「연결이 안 된다」와 「원천이
    느리다」를 구분할 근거를 응답에서 못 얻는다. 둘은 아주 다른 문제다.

    `pg_sleep` 으로 실제로 느린 쿼리를 만든다 — 대역이 아니라 진짜 타임아웃이다.
    """
    config, password = pg_config
    real_fetchval = asyncpg.Connection.fetchval

    async def sleep_instead(self, *_args, **kwargs):
        return await real_fetchval(self, "SELECT pg_sleep(5)", timeout=kwargs.get("timeout"))

    monkeypatch.setattr(asyncpg.Connection, "fetchval", sleep_instead)

    result = await PostgresDriver().probe(config, password, timeout_seconds=1)

    assert result.connected is False
    assert result.code == "timeout"


async def test_a_query_that_outlives_the_timeout_is_a_result_not_a_hang(pg_config, monkeypatch):
    """**락 뒤에 걸린 쿼리도 유한한 시간 안에 끝나야 한다.**

    `asyncpg.connect(..., timeout=...)` 는 연결 수립까지만 막는다. 그 뒤의
    `fetchval` 에 `timeout` 을 안 넘기면, 상대 DB 가 `ACCESS EXCLUSIVE` 락
    뒤에 걸려 있을 때 `POST /connections/{id}/test` 가 영원히 안 끝난다.

    `pg_sleep` 으로 실제로 느린 쿼리를 만든다 — 대역이 아니라 진짜 타임아웃이
    나는지 본다. `timeout_seconds` 를 1초 이하로 잡아 테스트가 오래 걸리지
    않게 한다. `probe` 가 넘긴 `timeout` 값을 그대로 물려주므로, 실제로 도는
    쿼리만 `pg_sleep` 으로 바꿔치기하면 된다.
    """
    config, password = pg_config
    real_fetchval = asyncpg.Connection.fetchval

    async def sleep_instead(self, *_args, **kwargs):
        return await real_fetchval(self, "SELECT pg_sleep(5)", timeout=kwargs.get("timeout"))

    monkeypatch.setattr(asyncpg.Connection, "fetchval", sleep_instead)

    result = await PostgresDriver().probe(config, password, timeout_seconds=1)

    assert result.connected is False
    assert "TimeoutError" in result.detail
