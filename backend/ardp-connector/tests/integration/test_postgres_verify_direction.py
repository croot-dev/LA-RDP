"""PostgresDriver.verify_direction 이 스키마 존재와 읽기 권한을 실제로 확인하는지 본다.

`probe` 와 달리 이것은 등록 시점에만 불린다. 실제 접속을 열기 때문에 단위 테스트가
아니라 여기 있다.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from urllib.parse import urlparse

import asyncpg
import pytest_asyncio

from src.drivers.postgres import PostgresConfig, PostgresDriver
from src.enums import ProbeCode


def _config_of(
    dsn: str, *, schema_name: str, username: str | None = None, secret: str | None = None
) -> tuple[PostgresConfig, str | None]:
    """`postgres_dsn` 픽스처가 주는 문자열을 드라이버가 받는 모양으로 옮긴다."""
    parsed = urlparse(dsn)
    config = PostgresConfig(
        host=parsed.hostname or "localhost",
        port=parsed.port or 5432,
        database=(parsed.path or "/postgres").lstrip("/"),
        schema_name=schema_name,
        username=username or parsed.username or "postgres",
        is_ssl=False,
    )
    return config, secret if username else parsed.password


@pytest_asyncio.fixture()
async def outsider(postgres_dsn: str) -> AsyncIterator[str]:
    """USAGE 권한이 없는 계정과, 그 계정에게 보이지 않는 스키마를 만든다.

    새 스키마는 소유자와 슈퍼유저만 USAGE 를 갖는다. 그래서 이 계정으로 보면
    스키마는 있는데 읽을 수 없는 상태가 된다. 검사가 실제로 권한을 보는지는
    이 상태에서만 드러난다. 슈퍼유저로만 확인하면 has_schema_privilege 가
    언제나 참이라 검사를 지워도 테스트가 통과한다.
    """
    admin = await asyncpg.connect(postgres_dsn)
    try:
        await admin.execute("DROP SCHEMA IF EXISTS locked CASCADE")
        await admin.execute("CREATE SCHEMA locked")
        await admin.execute("DROP ROLE IF EXISTS outsider")
        await admin.execute("CREATE ROLE outsider LOGIN PASSWORD 'outsider'")  # noqa: S608
        yield "outsider"
    finally:
        await admin.execute("DROP SCHEMA IF EXISTS locked CASCADE")
        await admin.execute("DROP ROLE IF EXISTS outsider")
        await admin.close()


async def test_a_readable_schema_passes(postgres_dsn: str):
    config, secret = _config_of(postgres_dsn, schema_name="public")

    result = await PostgresDriver().verify_direction(config, secret, direction_type="source")

    assert result.connected is True
    assert result.code is ProbeCode.OK


async def test_a_missing_schema_is_reported_as_not_found(postgres_dsn: str):
    config, secret = _config_of(postgres_dsn, schema_name="does_not_exist")

    result = await PostgresDriver().verify_direction(config, secret, direction_type="source")

    assert result.connected is False
    assert result.code is ProbeCode.PATH_NOT_FOUND
    assert "does_not_exist" in result.detail


async def test_a_schema_without_usage_is_refused(postgres_dsn: str, outsider: str):
    """**있는 스키마인데 읽을 수 없는 경우다.** 접속은 되고 스키마도 있으므로
    접속 검사만으로는 통과한다.
    """
    config, secret = _config_of(
        postgres_dsn,
        schema_name="locked",
        username=outsider,
        secret="outsider",  # noqa: S106 (테스트가 만든 계정의 비밀번호다)
    )

    result = await PostgresDriver().verify_direction(config, secret, direction_type="source")

    assert result.connected is False
    assert "권한" in result.detail


async def test_a_wrong_password_is_a_result_not_an_exception(postgres_dsn: str, outsider: str):
    """접속 실패도 결과다. 예외로 새어 나가면 등록이 500 이 된다."""
    config, _ = _config_of(
        postgres_dsn,
        schema_name="public",
        username=outsider,
        secret="wrong-password",  # noqa: S106 (실패를 일으키려고 일부러 넣는 값이다)
    )

    result = await PostgresDriver().verify_direction(
        config, "wrong-password", direction_type="source"
    )

    assert result.connected is False
    assert result.code is ProbeCode.AUTH_FAILED
