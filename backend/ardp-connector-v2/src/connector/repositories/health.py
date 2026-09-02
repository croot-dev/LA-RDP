"""저장소가 살아 있는지만 확인한다. 커넥션과 무관해서 파일을 따로 두었다."""

from __future__ import annotations

import asyncpg

_PING = "SELECT 1"


async def ping(pool: asyncpg.Pool) -> None:
    """연결되는지만 확인한다. 조회한 값은 보지 않고, 연결됐다는 사실만이 답이다."""
    async with pool.acquire() as conn:
        await conn.execute(_PING)
