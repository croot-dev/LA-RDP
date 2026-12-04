"""스캔과 스캔 항목의 SQL 을 실행한다. 값은 모두 `$n` 파라미터로 넘긴다."""

from __future__ import annotations

from collections.abc import Sequence

import asyncpg

from src.domain import Scan, ScanItem
from src.drivers.base import ScannedItem
from src.enums import ScanStatus
from src.repositories.sql import deleted_rows, like_safe

_INSERT = """
INSERT INTO ardp.con_scans (connection_id, source_path, status)
VALUES ($1, $2, $3)
RETURNING *
"""

_GET = "SELECT * FROM ardp.con_scans WHERE scan_id = $1"

#: error, started_at, finished_at 은 COALESCE 로 먼저 기록한 값을 유지한다. 덮어쓰면 실패 이유가
#: 비거나 소요 시간이 줄어들기 때문이다. queued·running 인 스캔만 바꾸므로 러너가 사용자의 취소를
#: 덮어쓰지 않는다. 이미 종료된 스캔이면 0행이 갱신되고 `set_status` 는 None 을 반환한다.
_SET_STATUS = """
UPDATE ardp.con_scans
SET status = $2,
    error = COALESCE($3, error),
    started_at  = COALESCE(started_at,  CASE WHEN $4 THEN now() END),
    finished_at = COALESCE(finished_at, CASE WHEN $5 THEN now() END),
    updated_at = now()
WHERE scan_id = $1 AND status IN ('queued', 'running')
RETURNING *
"""

#: 스캔 집계에 배치 값을 더한다. 계산한 값으로 덮어쓰면 그 사이에 실행된 다른 갱신이 사라진다.
_BUMP = """
UPDATE ardp.con_scans
SET item_count = item_count + $2,
    total_bytes = total_bytes + $3,
    unknown_size_count = unknown_size_count + $4,
    updated_at = now()
WHERE scan_id = $1
"""

#: `RETURNING` 으로 실제로 들어간 건수를 센다. `ON CONFLICT DO NOTHING` 이 있어서
#: 넘긴 개수와 다를 수 있고, `len(items)` 로 세면 집계가 실제 행 수보다 커진다.
#: `is_selected` 는 `NOT is_archive` 로 넣는다. 목록에서 기본으로 숨기는 압축 파일까지 선택하면
#: 사용자가 보지 못한 항목이 선택된 채 다음 단계로 넘어가기 때문이다.
_INSERT_ITEMS = """
INSERT INTO ardp.con_scan_items
    (scan_id, source_path, name, item_type, size_bytes, modified_at, is_archive, is_selected)
SELECT scan_id, source_path, name, item_type, size_bytes, modified_at,
       is_archive, NOT is_archive
FROM unnest(
    $1::bigint[], $2::text[], $3::text[], $4::text[],
    $5::bigint[], $6::timestamptz[], $7::boolean[]
) AS t(scan_id, source_path, name, item_type, size_bytes, modified_at, is_archive)
ON CONFLICT (scan_id, source_path) DO NOTHING
RETURNING size_bytes
"""

#: 취소 가능 여부는 조건부 UPDATE 하나로 판정한다. 먼저 읽고 쓰면 그 사이 러너가 done 을
#: 기록한 스캔이 취소 상태로 덮이기 때문이다. 항목 집계도 함께 0 으로 만든다. 항목만 지우면
#: 화면이 집계 건수를 표시하면서 목록은 비게 되기 때문이다.
_CANCEL = """
UPDATE ardp.con_scans
SET status = $2,
    item_count = 0,
    total_bytes = 0,
    unknown_size_count = 0,
    finished_at = COALESCE(finished_at, now()),
    updated_at = now()
WHERE scan_id = $1 AND status IN ('queued', 'running')
RETURNING *
"""

#: 기동할 때 한 번 실행해 queued·running 으로 남은 스캔을 interrupted 로 바꾼다. 그대로 두면
#: 화면이 끝나지 않을 스캔을 계속 진행 중으로 표시한다.
_MARK_ORPHANS = """
UPDATE ardp.con_scans
SET status = $1, error = $2, finished_at = now(), updated_at = now()
WHERE status IN ('queued', 'running')
"""

_ITEM_BASE = "SELECT * FROM ardp.con_scan_items"
_ITEM_COUNT = "SELECT count(*) AS total FROM ardp.con_scan_items"
_SELECTED_COUNT = (
    "SELECT count(*) AS total FROM ardp.con_scan_items WHERE scan_id = $1 AND is_selected"
)
#: 선택 여부와 함께 `updated_at` 을 갱신한다. 이 테이블에는 트리거가 없어 빠뜨리면 `updated_at` 이
#: 삽입 시각으로 남는다.
_SET_SELECTED = "UPDATE ardp.con_scan_items SET updated_at = now(), is_selected"

_SCAN_BASE = "SELECT * FROM ardp.con_scans"
_SCAN_COUNT = "SELECT count(*) AS total FROM ardp.con_scans"
_DELETE_ITEMS_OF_SCAN = "DELETE FROM ardp.con_scan_items WHERE scan_id = $1"
_DELETE_SCAN = "DELETE FROM ardp.con_scans WHERE scan_id = $1"

#: 러너가 취소를 확인한 뒤 `clear_items` 에서 집계를 0 으로 되돌린다. `cancel` 이후에도 배치 하나가
#: 더 저장될 수 있기 때문이다. 호출자가 취소를 확인한 러너뿐이고 멱등이라 상태 조건은 두지 않는다.
_RESET_COUNTS = """
UPDATE ardp.con_scans
SET item_count = 0, total_bytes = 0, unknown_size_count = 0, updated_at = now()
WHERE scan_id = $1
"""


def _scan_filters(
    scan_ids: list[int] | None, connection_id: int | None, source_path: str, status: str
) -> tuple[str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []

    if scan_ids is not None:
        # 화면이 자신이 만든 스캔의 id 목록으로 조회하는 경우다. 전체 목록을 받아 거르지 않아도
        # 되고, 다른 사용자의 스캔이 섞이지 않는다.
        params.append(scan_ids)
        clauses.append(f"scan_id = ANY(${len(params)})")
    if connection_id is not None:
        params.append(connection_id)
        clauses.append(f"connection_id = ${len(params)}")
    if source_path:
        params.append(source_path)
        clauses.append(f"source_path = ${len(params)}")
    if status:
        params.append(status)
        clauses.append(f"status = ${len(params)}")

    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params


def _item_of(row: asyncpg.Record) -> ScanItem:
    return ScanItem(
        item_id=row["item_id"],
        scan_id=row["scan_id"],
        source_path=row["source_path"],
        name=row["name"],
        item_type=row["item_type"],
        size_bytes=row["size_bytes"],
        modified_at=row["modified_at"],
        is_archive=row["is_archive"],
        is_selected=row["is_selected"],
    )


def _item_filters(scan_id: int, q: str, include_archives: bool) -> tuple[str, list[object]]:
    """스캔 항목 조회의 WHERE 절과 파라미터를 만든다. 검색어 조건은 값이 있을 때만 추가한다."""
    clauses = ["scan_id = $1"]
    params: list[object] = [scan_id]

    if q:
        params.append(f"%{like_safe(q)}%")
        clauses.append(f"(name ILIKE ${len(params)} OR source_path ILIKE ${len(params)})")
    if not include_archives:
        # 압축 파일은 스캔할 때 제외하지 않고 저장해 두며, 조회할 때만 이 조건으로 거른다.
        clauses.append("NOT is_archive")

    return " AND ".join(clauses), params


def _scan_of(row: asyncpg.Record) -> Scan:
    return Scan(
        scan_id=row["scan_id"],
        connection_id=row["connection_id"],
        source_path=row["source_path"],
        status=ScanStatus(row["status"]),
        item_count=row["item_count"],
        total_bytes=row["total_bytes"],
        unknown_size_count=row["unknown_size_count"],
        error=row["error"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        created_at=row["created_at"],
    )


class ScanRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, *, connection_id: int, source_path: str) -> Scan:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_INSERT, connection_id, source_path, str(ScanStatus.QUEUED))
        assert row is not None
        return _scan_of(row)

    async def get(self, scan_id: int) -> Scan | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, scan_id)
        return _scan_of(row) if row else None

    async def set_status(
        self,
        scan_id: int,
        status: ScanStatus,
        *,
        error: str | None = None,
        started: bool = False,
        finished: bool = False,
    ) -> Scan | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_SET_STATUS, scan_id, str(status), error, started, finished)
        return _scan_of(row) if row else None

    async def insert_items(
        self, scan_id: int, items: Sequence[ScannedItem]
    ) -> tuple[int, int, int]:
        """항목 한 배치를 한 트랜잭션으로 저장하고 스캔 집계를 갱신한다."""
        if not items:
            return 0, 0, 0

        async with self._pool.acquire() as conn, conn.transaction():
            inserted = await conn.fetch(
                _INSERT_ITEMS,
                [scan_id] * len(items),
                [item.source_path for item in items],
                [item.name for item in items],
                [item.item_type for item in items],
                [item.size_bytes for item in items],
                [item.modified_at for item in items],
                [item.is_archive for item in items],
            )
            added = len(inserted)
            byte_total = sum(row["size_bytes"] or 0 for row in inserted)
            # 크기를 모르는 항목의 개수다. size_bytes 컬럼 자체는 null 로 남지만
            # byte_total 은 그것을 0 으로 계산한 합계다. 이 숫자가 없으면 그 안에
            # 몇 건이 포함되어 있는지 화면 어디에도 드러나지 않는다.
            unknown_size_count = sum(1 for row in inserted if row["size_bytes"] is None)
            # 항목 저장과 같은 트랜잭션에서 집계를 갱신한다. 나누면 중간에 중단될 때
            # item_count 가 실제 행 수와 어긋난 채로 남기 때문이다.
            await conn.execute(_BUMP, scan_id, added, byte_total, unknown_size_count)

        return added, byte_total, unknown_size_count

    async def cancel(self, scan_id: int) -> Scan | None:
        """queued·running 스캔을 cancelled 로 바꾸고 같은 트랜잭션에서 항목을 지운다.

        스캔이 없거나 이미 끝났으면 아무것도 지우지 않고 None 을 반환하며, 두 경우는 서비스가
        구분한다. 트랜잭션을 나누면 집계는 0 인데 항목이 남는 상태가 생길 수 있다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(_CANCEL, scan_id, str(ScanStatus.CANCELLED))
            if row is not None:
                await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
        return _scan_of(row) if row else None

    async def clear_items(self, scan_id: int) -> None:
        """취소된 스캔에 뒤늦게 저장된 항목을 지우고 집계를 0 으로 되돌린다.

        러너는 배치 경계에서 취소를 확인하므로 `cancel()` 이 항목을 지운 뒤에도 배치가 한 번 더
        저장될 수 있다. 호출자가 취소를 확인한 러너뿐이고 멱등이라 상태 조건 없이 지운다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
            await conn.execute(_RESET_COUNTS, scan_id)

    async def mark_orphans_interrupted(self) -> int:
        """기동할 때 queued·running 으로 남은 스캔을 `interrupted` 로 바꾸고 건수를 반환한다.

        프로세스가 하나만 실행된다고 가정한다. 여러 개가 실행되면 나중 프로세스가 앞 프로세스의
        실행 중인 스캔을 중단으로 표시한다. 자동 재실행은 선점 장치가 필요해 하지 않는다.
        """
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                _MARK_ORPHANS,
                str(ScanStatus.INTERRUPTED),
                "프로세스가 재시작되어 스캔이 중단됐다. 다시 실행하면 된다",
            )
        return int(result.rsplit(" ", 1)[-1])

    async def list_items(
        self,
        scan_id: int,
        *,
        q: str = "",
        include_archives: bool = False,
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[ScanItem], int]:
        where, params = _item_filters(scan_id, q, include_archives)
        rows_sql = (
            f"{_ITEM_BASE} WHERE {where} ORDER BY source_path "
            f"OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
        )
        async with self._pool.acquire() as conn:
            # `total` 과 행 목록을 같은 시점 기준으로 조회하도록 `repeatable_read` 트랜잭션을 쓴다.
            # `read_committed` 는 쿼리마다 스냅샷을 새로 만들어, 그 사이 다른 요청이 행을 추가하면
            # 전체 건수와 목록 건수가 어긋나기 때문이다.
            async with conn.transaction(isolation="repeatable_read"):
                total = await conn.fetchval(f"{_ITEM_COUNT} WHERE {where}", *params)
                rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_item_of(row) for row in rows], int(total)

    async def selected_count(self, scan_id: int) -> int:
        async with self._pool.acquire() as conn:
            return int(await conn.fetchval(_SELECTED_COUNT, scan_id))

    async def set_selection(
        self,
        scan_id: int,
        *,
        is_selected: bool,
        item_ids: list[int] | None,
        q: str = "",
        include_archives: bool = False,
    ) -> int:
        """항목의 선택 여부를 바꾸고 바뀐 행 수를 반환한다.

        `item_ids` 가 None 이면 현재 필터에 맞는 항목 전체를 바꾼다. `item_ids` 가 있으면 필터를
        적용하지 않는다. 기본값 `include_archives=false` 때문에 지정한 압축 파일이 빠지기 때문이다.
        """
        if item_ids is not None:
            # 지정한 항목만 바꾸되 `scan_id` 조건은 유지한다. 다른 스캔의 항목을 바꾸지 않기
            # 위해서다.
            where = "scan_id = $1 AND item_id = ANY($2)"
            params: list[object] = [scan_id, item_ids]
        else:
            where, params = _item_filters(scan_id, q, include_archives)

        params.append(is_selected)
        sql = f"{_SET_SELECTED} = ${len(params)} WHERE {where}"

        async with self._pool.acquire() as conn:
            result = await conn.execute(sql, *params)
        return int(result.rsplit(" ", 1)[-1])

    async def list_scans(
        self,
        *,
        scan_ids: list[int] | None = None,
        connection_id: int | None = None,
        source_path: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[Scan], int]:
        where, params = _scan_filters(scan_ids, connection_id, source_path, status)
        rows_sql = (
            f"{_SCAN_BASE}{where} ORDER BY created_at DESC, scan_id DESC "
            f"OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
        )
        async with self._pool.acquire() as conn:
            # `total` 과 행 목록을 같은 시점 기준으로 조회하도록 `repeatable_read` 트랜잭션을 쓴다.
            # `read_committed` 는 쿼리마다 스냅샷을 새로 만들어, 그 사이 다른 요청이 행을 추가하면
            # 전체 건수와 목록 건수가 어긋나기 때문이다.
            async with conn.transaction(isolation="repeatable_read"):
                total = await conn.fetchval(f"{_SCAN_COUNT}{where}", *params)
                rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_scan_of(row) for row in rows], int(total)

    async def delete(self, scan_id: int) -> bool:
        """스캔과 그 항목을 한 트랜잭션에서 삭제한다.

        FK 가 없어 DB 가 항목을 지우지 않으므로, 중간에 중단되어 고아 항목이 남지 않게 한다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
            result = await conn.execute(_DELETE_SCAN, scan_id)
        return deleted_rows(result) > 0
