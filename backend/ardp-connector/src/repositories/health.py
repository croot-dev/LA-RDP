"""저장소가 살아 있는지만 확인한다. 커넥션과 무관해서 파일을 따로 두었다."""

from __future__ import annotations

import asyncpg

_PING = "SELECT 1"

#: 오케스트레이터의 접속 정보 사본 표가 있는가. `doctor` 가 배포 전에 확인한다.
_JOB_CONNECTION_EXISTS = "SELECT to_regclass('ardp.orc_job_connection') IS NOT NULL"


async def ping(pool: asyncpg.Pool) -> None:
    """연결되는지만 확인한다. 조회한 값은 보지 않고, 연결됐다는 사실만이 답이다."""
    async with pool.acquire() as conn:
        await conn.execute(_PING)


async def job_connection_table_exists(pool: asyncpg.Pool) -> bool:
    """오케스트레이터 migrate 가 돌았는가. 없으면 수집 접수가 전부 503 이다."""
    async with pool.acquire() as conn:
        found: bool = await conn.fetchval(_JOB_CONNECTION_EXISTS)
    return found
