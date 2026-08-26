"""asyncpg 풀. ORM 을 두지 않는다 — SQL 이 코드에 그대로 보이는 쪽을 택했다."""

from __future__ import annotations

import asyncpg

from connector.config import Settings


async def create_pool(settings: Settings) -> asyncpg.Pool:
    """요청을 «동시에» 받으므로 연결 하나를 공유하지 않는다.

    공유하면 두 요청이 같은 커서를 밟고, 그 증상은 부하가 있을 때만 나타난다.
    """
    pool = await asyncpg.create_pool(
        settings.pg_dsn,
        min_size=settings.pg_pool_min,
        max_size=settings.pg_pool_max,
    )
    if pool is None:  # pragma: no cover — asyncpg 계약상 None 이 올 수 있다
        raise RuntimeError("커넥션 풀을 만들지 못했다")
    return pool
