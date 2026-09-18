"""SQL 은 여기에 상수로 모은다. 흩어지면 어떤 쿼리가 실행되는지 알기 위해 코드를 전부 읽어야 한다.

값은 언제나 $1 파라미터다. 문자열 조립으로 SQL 을 만들지 않는다.
"""

from __future__ import annotations

import json
from typing import Any, cast

import asyncpg

from src.domain import Connection
from src.enums import ConnectionStatus
from src.errors import DuplicateName
from src.repositories.sql import deleted_rows, like_safe

_INSERT = """
INSERT INTO ardp.con_connections
    (name, connection_type, direction_type, config, secret, description, status)
VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7)
RETURNING *
"""

_GET = "SELECT * FROM ardp.con_connections WHERE connection_id = $1"

_GET_SECRET = "SELECT secret FROM ardp.con_connections WHERE connection_id = $1"  # noqa: S105 (SQL 문자열이다. 자격증명 값이 아니다)

#: 값이 지정된 조건만 골라서 덧붙인다. WHERE ($1 = '' OR ...) 로 묶으면 인덱스를 타지 못한다.
_LIST_BASE = "SELECT * FROM ardp.con_connections"
_COUNT_BASE = "SELECT count(*) AS total FROM ardp.con_connections"

#: keep_secret 이 true 면 secret 을 건드리지 않는다.
#: COALESCE 를 쓰지 않는 이유는 비밀번호를 지우는 것과 보내지 않은 것을 구분해야 하기 때문이다.
_UPDATE_KEEPING_SECRET = """
UPDATE ardp.con_connections
SET name = $2, config = $3::jsonb, description = $4, updated_at = now()
WHERE connection_id = $1
RETURNING *
"""  # noqa: S105 (SQL 문자열이다. 자격증명 값이 아니다)

_UPDATE_WITH_SECRET = """
UPDATE ardp.con_connections
SET name = $2, config = $3::jsonb, description = $4,
    secret = $5, updated_at = now()
WHERE connection_id = $1
RETURNING *
"""  # noqa: S105 (SQL 문자열이다. 자격증명 값이 아니다)

_DELETE = "DELETE FROM ardp.con_connections WHERE connection_id = $1"

#: FK 가 없으므로 CASCADE 도 없다. 자식 행부터 한 트랜잭션으로 지운다.
_DELETE_ITEMS_OF_CONNECTION = """
DELETE FROM ardp.con_scan_items
 WHERE scan_id IN (SELECT scan_id FROM ardp.con_scans WHERE connection_id = $1)
"""
_DELETE_SCANS_OF_CONNECTION = "DELETE FROM ardp.con_scans WHERE connection_id = $1"

_RECORD_PROBE = """
UPDATE ardp.con_connections
SET status = $2, last_tested_at = now(), last_latency_ms = $3,
    last_error = $4, updated_at = now()
WHERE connection_id = $1
RETURNING *
"""


def _filters(
    q: str, connection_type: str, direction_type: str, status: str
) -> tuple[list[str], list[Any]]:
    """조건 조각과 파라미터를 함께 반환한다. 값은 언제나 $n 으로 넘기고 문자열로 조립하지 않는다."""
    clauses: list[str] = []
    params: list[Any] = []

    if q:
        params.append(f"%{like_safe(q)}%")
        # config 만 본다. 자격증명은 그 밖에 있으므로 검색이 비밀번호를 안 훑는다.
        clauses.append(f"(name ILIKE ${len(params)} OR config::text ILIKE ${len(params)})")
    if connection_type:
        params.append(connection_type)
        clauses.append(f"connection_type = ${len(params)}")
    if direction_type:
        params.append(direction_type)
        clauses.append(f"direction_type = ${len(params)}")
    if status:
        params.append(status)
        clauses.append(f"status = ${len(params)}")

    return clauses, params


def _connection_of(row: asyncpg.Record) -> Connection:
    """행을 도메인 객체로 바꾼다.

    ORM 이 해주던 일을 직접 쓰므로, 컬럼을 더하면 여기도 고쳐야 한다.
    """
    return Connection(
        connection_id=row["connection_id"],
        name=row["name"],
        connection_type=row["connection_type"],
        direction_type=row["direction_type"],
        config=json.loads(row["config"]) if isinstance(row["config"], str) else row["config"],
        description=row["description"],
        status=ConnectionStatus(row["status"]),
        last_tested_at=row["last_tested_at"],
        last_latency_ms=row["last_latency_ms"],
        last_error=row["last_error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class ConnectionRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(
        self,
        *,
        name: str,
        connection_type: str,
        direction_type: str,
        config: dict[str, Any],
        secret: str | None,
        description: str,
    ) -> Connection:
        """이름 중복은 **DB 유니크 위반을 잡는다.**

        미리 SELECT 해서 확인하면 그 사이에 다른 요청이 같은 이름을 넣는
        경쟁 상태가 남는다.
        """
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    _INSERT,
                    name,
                    connection_type,
                    direction_type,
                    json.dumps(config),
                    secret,
                    description,
                    str(ConnectionStatus.UNVERIFIED),
                )
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateName(f"이미 같은 이름의 커넥션이 있다: {name}") from exc

        assert row is not None
        return _connection_of(row)

    async def get(self, connection_id: int) -> Connection | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, connection_id)
        return _connection_of(row) if row else None

    async def get_secret(self, connection_id: int) -> str | None:
        """평문 컬럼을 그대로 읽는다 (MVP 범위, spec §18)."""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET_SECRET, connection_id)
        if row is None:
            return None
        return cast(str | None, row["secret"])

    async def list_page(
        self,
        *,
        q: str = "",
        connection_type: str = "",
        direction_type: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[Connection], int]:
        clauses, params = _filters(q, connection_type, direction_type, status)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""

        rows_sql = (
            # `connection_id` 를 덧붙여 전순서로 만든다. created_at 만으로는 값이 같을 때
            # 페이지 경계에서 같은 행이 두 번 나오거나 하나가 사라진다.
            f"{_LIST_BASE}{where} ORDER BY created_at DESC, connection_id DESC "
            f"OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
        )
        async with self._pool.acquire() as conn:
            # **`total` 과 행 목록이 같은 시점을 조회해야 한다.** 두 문장을 그냥
            # 이어서 실행하면 문장마다 스냅샷이 새로 잡혀서, 그 사이에 다른 요청이
            # 행을 넣으면 총 4건이라고 하면서 목록은 3건인 응답이 나간다. 페이지
            # 경계에서는 2페이지가 통째로 비기도 한다.
            #
            # **`read_committed` 로는 해결되지 않는다.** 그 격리 수준은 문장마다
            # 스냅샷을 새로 잡기 때문이다. `repeatable_read` 여야 트랜잭션 전체가
            # 같은 시점을 조회한다.
            async with conn.transaction(isolation="repeatable_read"):
                total = await conn.fetchval(f"{_COUNT_BASE}{where}", *params)
                rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_connection_of(row) for row in rows], int(total)

    async def update(
        self,
        connection_id: int,
        *,
        name: str,
        config: dict[str, Any],
        secret: str | None,
        description: str,
        keep_secret: bool,
    ) -> Connection | None:
        sql = _UPDATE_KEEPING_SECRET if keep_secret else _UPDATE_WITH_SECRET
        args: list[Any] = [connection_id, name, json.dumps(config), description]
        if not keep_secret:
            args.append(secret)

        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(sql, *args)
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateName(f"이미 같은 이름의 커넥션이 있다: {name}") from exc

        return _connection_of(row) if row else None

    async def delete(self, connection_id: int) -> bool:
        """**진짜로 지운다.** soft delete 면 이름 유니크를 계속 잡고 있어서
        지웠는데 같은 이름으로 다시 만들 수 없는 상태가 된다.

        **자식부터, 한 트랜잭션으로.** FK 가 없으므로 DB 가 대신 해 주지 않는다.
        나눠서 지우면 그 사이에서 중단됐을 때 주인 없는 스캔과 항목이 남는다.
        화면에는 보이지 않으면서 DB 에는 계속 남아 있는 행이 된다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_CONNECTION, connection_id)
            await conn.execute(_DELETE_SCANS_OF_CONNECTION, connection_id)
            result = await conn.execute(_DELETE, connection_id)
        return deleted_rows(result) > 0

    async def record_probe(
        self, connection_id: int, *, status: str, latency_ms: int, error: str | None
    ) -> Connection | None:
        """status 를 기록하는 경로는 **여기 하나뿐이다.** 그래서 값이 두 갈래로 갈리지 않는다."""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_RECORD_PROBE, connection_id, status, latency_ms, error)
        return _connection_of(row) if row else None
