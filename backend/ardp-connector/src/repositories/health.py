"""DB 연결과 오케스트레이터 테이블 존재 여부를 확인한다. 커넥션 저장소와 관계없어 파일을 나눈다."""

from __future__ import annotations

import asyncpg

_PING = "SELECT 1"

#: 오케스트레이터의 접속 정보 사본 테이블이 있는지 조회한다. `doctor` 가 배포 전에 확인한다.
_JOB_CONNECTION_EXISTS = "SELECT to_regclass('ardp.orc_job_connection') IS NOT NULL"


async def ping(pool: asyncpg.Pool) -> None:
    """DB 에 `SELECT 1` 을 실행해 연결할 수 있는지 확인한다. 실패하면 예외를 그대로 낸다."""
    async with pool.acquire() as conn:
        await conn.execute(_PING)


async def job_connection_table_exists(pool: asyncpg.Pool) -> bool:
    """`ardp.orc_job_connection` 테이블이 있는지 반환한다.

    오케스트레이터 마이그레이션이 실행되지 않아 테이블이 없으면 `/main/execute` 가 모두 503 을
    반환한다.
    """
    async with pool.acquire() as conn:
        found: bool = await conn.fetchval(_JOB_CONNECTION_EXISTS)
    return found
