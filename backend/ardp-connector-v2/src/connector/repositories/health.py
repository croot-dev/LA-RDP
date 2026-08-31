"""저장소가 «살아 있는가»만 묻는다. 커넥션과 무관하다 — 그래서 파일이 따로다."""

from __future__ import annotations

import asyncpg

_PING = "SELECT 1"


async def ping(pool: asyncpg.Pool) -> None:
    """닿는가. 값은 안 본다 — 닿았다는 사실만이 답이다."""
    async with pool.acquire() as conn:
        await conn.execute(_PING)
