"""커넥션 테이블의 SQL 을 실행한다. 쿼리는 모듈 상수로 모으고 값은 모두 `$n` 파라미터로 넘긴다.

쿼리가 여러 곳에 흩어지면 어떤 SQL 이 실행되는지 알기 위해 코드를 전부 읽어야 하기 때문이다.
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

#: 목록 조건은 `_filters` 가 값이 있는 것만 WHERE 에 추가한다. 모든 조건을 `($1 = '' OR ...)` 로
#: 넣으면 인덱스를 쓰지 못하기 때문이다.
_LIST_BASE = "SELECT * FROM ardp.con_connections"
_COUNT_BASE = "SELECT count(*) AS total FROM ardp.con_connections"

#: `keep_secret` 이 참이면 이 문장으로 secret 을 바꾸지 않는다. COALESCE 로 합치지 않는 이유는
#: secret 을 지우는 요청과 secret 을 보내지 않은 요청을 구분해야 하기 때문이다.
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

#: FK 가 없어 CASCADE 삭제도 없다. `delete` 가 하위 행부터 한 트랜잭션에서 지운다.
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
        # 이름과 config 만 검색한다. 자격증명은 config 밖에 있으므로 검색 대상에 들어가지 않는다.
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
    """DB 행을 `Connection` 으로 바꾼다. 컬럼을 추가하면 이 함수도 함께 고친다."""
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
        """커넥션을 저장한다. 이름 중복은 DB 유니크 제약 위반으로 판정한다.

        미리 SELECT 로 확인하면 그 사이 다른 요청이 같은 이름을 넣는 경쟁 상태가 남기 때문이다.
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
        """자격증명을 평문 컬럼에서 그대로 읽는다.

        암호화 여부는 아직 정하지 않았다 (`docs/design/0001-connection-management.md` 의 미정 항목).
        """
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
            # `connection_id` 를 정렬 키에 추가해 순서를 하나로 고정한다. created_at 이 같은 행이
            # 있으면 페이지 경계에서 같은 행이 두 번 나오거나 빠질 수 있기 때문이다.
            f"{_LIST_BASE}{where} ORDER BY created_at DESC, connection_id DESC "
            f"OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
        )
        async with self._pool.acquire() as conn:
            # `total` 과 행 목록을 같은 시점 기준으로 조회하도록 `repeatable_read` 트랜잭션을 쓴다.
            # `read_committed` 는 쿼리마다 스냅샷을 새로 만들어, 그 사이 다른 요청이 행을 추가하면
            # 전체 건수와 목록 건수가 어긋나기 때문이다.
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
        """커넥션과 그 스캔·항목을 한 트랜잭션에서 실제로 삭제한다.

        soft delete 로 남기면 이름 유니크 제약 때문에 같은 이름으로 다시 만들 수 없다. FK 가 없어
        DB 가 하위 행을 지우지 않으므로, 중간에 중단되어 고아 행이 남지 않게 한 트랜잭션에서 지운다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_CONNECTION, connection_id)
            await conn.execute(_DELETE_SCANS_OF_CONNECTION, connection_id)
            result = await conn.execute(_DELETE, connection_id)
        return deleted_rows(result) > 0

    async def record_probe(
        self, connection_id: int, *, status: str, latency_ms: int, error: str | None
    ) -> Connection | None:
        """연결 테스트 결과로 커넥션 상태를 기록한다. 등록 후 상태를 바꾸는 곳은 이 메서드뿐이다."""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_RECORD_PROBE, connection_id, status, latency_ms, error)
        return _connection_of(row) if row else None
