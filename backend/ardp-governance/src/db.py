"""Postgres 연결 풀과 트랜잭션 진입점."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

#: 쓰기 트랜잭션의 행위자. 인증 도입 전까지 고정값.
#:
#: `ardp.actor()` 가 이 값을 읽어 `updated_by` 와 `gov_change_log.changed_by` 에
#: 기록한다. 미설정 시 접속 계정이 남아 이력의 행위자 추적 불가.
SYSTEM_ACTOR = "ardp"


def create_pool(dsn: str) -> ConnectionPool:
    """Postgres 연결 풀.

    `min_size=0` 이라 생성 시점에 미접속. DB 없이도 단독 기동이 가능해야 하기
    때문(CLAUDE.md 0장). `open=False` 는 첫 요청이 `PoolClosed` 로 실패하므로 사용 불가.

    Args:
        dsn: Postgres 접속 문자열. 루트 `.env` 의 `ARDP_PG_DSN`.
    """
    return ConnectionPool(dsn, min_size=0, max_size=8, kwargs={"row_factory": dict_row})


@contextmanager
def writing(pool: ConnectionPool, actor: str = SYSTEM_ACTOR) -> Iterator[psycopg.Connection]:
    """쓰기 트랜잭션. 진입 시 `ardp.actor` 설정.

    `set_config(..., true)` 라 이 트랜잭션에서만 유효. 라우트마다 설정하면 누락 시
    행위자 없는 이력이 생기므로 여기서 일괄 처리.

    Args:
        pool: 연결 풀.
        actor: 이력에 기록할 행위자. 인증 도입 전까지 `SYSTEM_ACTOR`.
    """
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT set_config('ardp.actor', %s, true)", (actor,))
        yield conn


@contextmanager
def reading(pool: ConnectionPool) -> Iterator[psycopg.Connection]:
    """조회용 연결. 이력을 남기지 않으므로 actor 불필요."""
    with pool.connection() as conn:
        yield conn


__all__ = ["SYSTEM_ACTOR", "create_pool", "reading", "writing"]
