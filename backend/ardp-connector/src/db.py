"""asyncpg 커넥션 풀을 만든다. ORM 없이 SQL 을 직접 실행한다."""

from __future__ import annotations

import asyncpg

from src.config import Settings


async def create_pool(settings: Settings) -> asyncpg.Pool:
    """설정의 DSN 과 크기로 커넥션 풀을 만든다.

    asyncpg 연결 하나는 동시에 쿼리 하나만 실행할 수 있어, 요청끼리 연결을 공유하면 부하가 있을 때만
    오류가 난다.
    """
    pool = await asyncpg.create_pool(
        settings.pg_dsn,
        min_size=settings.pg_pool_min,
        max_size=settings.pg_pool_max,
    )
    if pool is None:  # pragma: no cover (asyncpg 계약상 None 이 올 수 있다)
        raise RuntimeError("커넥션 풀을 만들지 못했다")
    return pool
