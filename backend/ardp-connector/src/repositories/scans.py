"""스캔의 SQL. 값은 언제나 $n 이다."""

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

#: error · started_at · finished_at 은 COALESCE 로 먼저 쓴 값을 지킨다. 덮어쓰면
#: failed 인데 이유가 비거나 소요 시간이 줄어든다.
#: `WHERE` 의 상태 조건은 러너가 사용자의 취소를 덮어쓰지 못하게 막는다.
#: 0행이면 이 호출이 기록할 차례가 아니라는 뜻이다.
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

#: 배치마다 값을 더한다. 덮어쓰면 동시에 실행 중인 다른 배치의 결과가 사라진다.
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
#: `is_selected` 는 목록에 보이는지를 따라간다. 압축 파일을 숨기면서 선택까지
#: 켜 두면 사용자가 본 적 없는 항목이 선택된 채 넘어간다 (설계 ① §7).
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

#: 기동할 때 한 번만 실행한다. 중단된 스캔을 running 인 채로 두면 화면이 계속
#: 스캔 중으로 표시한다.
#: **조건부 UPDATE 하나로 판정한다.** 먼저 읽고 나서 쓰면 그 사이에 러너가
#: done 을 기록할 수 있고, 그러면 이미 끝난 스캔이 취소 상태로 덮인다. 화면에는
#: 취소됨으로 보이는데 항목은 전부 들어와 있는 상태가 되고, 아무도 그 어긋남을
#: 알아차리지 못한다. 조건을 SQL 안에 두면 먼저 반영되는 쪽만 성공한다.
#:
#: **집계도 여기서 함께 0 으로 만든다.** 항목만 지우고 집계를 남기면 화면이
#: 237개라고 표시하면서 목록은 비어 있는 상태가 된다 (사용자 결정, spec §11).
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
#: `updated_at` 을 함께 민다. 이 표에 트리거가 없어서 갱신하는 쪽이 직접 적는다.
#: 빠뜨리면 컬럼은 있는데 값이 삽입 시각에 멈춰 거짓말을 한다.
_SET_SELECTED = "UPDATE ardp.con_scan_items SET updated_at = now(), is_selected"

_SCAN_BASE = "SELECT * FROM ardp.con_scans"
_SCAN_COUNT = "SELECT count(*) AS total FROM ardp.con_scans"
_DELETE_ITEMS_OF_SCAN = "DELETE FROM ardp.con_scan_items WHERE scan_id = $1"
_DELETE_SCAN = "DELETE FROM ardp.con_scans WHERE scan_id = $1"

#: 러너가 취소를 알아차렸을 때 마지막으로 호출한다 (spec §12). 취소를 처리한
#: 쪽이 이미 지운 뒤에도, 배치 경계 사이의 틈으로 한 번 더 들어간 항목이 있을
#: 수 있기 때문이다. 상태 조건을 두지 않는 이유는 이것을 호출하는 것이 이미
#: 취소를 확인한 러너뿐이고, 두 곳에서 겹쳐 호출해도 멱등이기 때문이다.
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
        # 프론트가 자기가 만든 스캔의 id 를 들고 있다가 그것들만 조회하는 경로입니다.
        # 목록 전체를 받아 걸러내지 않아도 되므로, 다른 사용자의 스캔이 섞이지 않습니다.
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
    """값이 지정된 조건만 골라서 덧붙인다."""
    clauses = ["scan_id = $1"]
    params: list[object] = [scan_id]

    if q:
        params.append(f"%{like_safe(q)}%")
        clauses.append(f"(name ILIKE ${len(params)} OR source_path ILIKE ${len(params)})")
    if not include_archives:
        # 압축 파일 포함 여부는 스캔 옵션이 아니라 조회 필터다 (spec 7장).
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
        """한 배치를 한 트랜잭션으로 적재한다. **`is_selected` 는 컬럼 목록에
        없고 기본값(`true`)에 맡긴다.** 새 스캔의 항목은 전부 선택된 상태로 들어온다.
        """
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
            # **같은 트랜잭션이어야 한다.** 여기를 나눠 놓고 그 사이에서 중단되면
            # item_count 가 실제 행 수와 어긋난 채로 남고, 그 어긋남을 아무도
            # 알아차리지 못한다. 실제와 다른 237개를 화면에 표시하게 된다.
            await conn.execute(_BUMP, scan_id, added, byte_total, unknown_size_count)

        return added, byte_total, unknown_size_count

    async def cancel(self, scan_id: int) -> Scan | None:
        """취소되면 그 행을 반환하고, 조건이 맞지 않으면 `None` 을 반환한다.

        `None` 은 없는 스캔과 이미 끝난 스캔 둘 다를 뜻한다. 구분은 서비스가 한다.

        항목 삭제를 같은 트랜잭션에 둔다. 나누면 집계는 0인데 항목은 남는 상태가
        생긴다. 갱신에 실패한 경우에는 지우지 않는다. `done` 의 항목이기 때문이다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(_CANCEL, scan_id, str(ScanStatus.CANCELLED))
            if row is not None:
                await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
        return _scan_of(row) if row else None

    async def clear_items(self, scan_id: int) -> None:
        """이미 취소된 스캔에 뒤늦게 들어간 항목을 지운다 (spec §12).

        취소는 즉시 반영되지 않고 러너가 배치 경계에서 확인하기 때문에,
        `cancel()` 이 항목을 지운 뒤에도 배치가 한 번 더 들어갈 수 있다.
        상태 조건 없이 지운다. 이것을 호출하는 것은 이미 취소를 확인한 러너뿐이고,
        `cancel()` 과 겹쳐 호출해도 멱등이기 때문이다. **이 호출이 없으면 취소한
        스캔에 항목이 남을 수 있어서** 러너 쪽에도 같은 정리를 둔다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
            await conn.execute(_RESET_COUNTS, scan_id)

    async def mark_orphans_interrupted(self) -> int:
        """기동할 때 한 번만 실행한다. 중단된 스캔을 `interrupted` 로 표시한다.

        **프로세스가 하나만 뜬다는 전제 위에 있다.** 여러 개가 뜨면 나중 것이
        먼저 것의 실행 중인 스캔을 중단으로 표시한다. 임대와 헬스 신호가 필요한데
        지금은 없다.

        자동으로 재실행하지 않는다. 그러려면 선점 장치가 필요하고, 그것은 워커와
        큐를 다시 들이는 길이다.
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
            # **`total` 과 행 목록이 같은 시점을 조회해야 한다.** 두 문장을 그냥
            # 이어서 실행하면 문장마다 스냅샷이 새로 잡혀서, 그 사이에 다른 요청이
            # 행을 넣으면 총 4건이라고 하면서 목록은 3건인 응답이 나간다. 페이지
            # 경계에서는 2페이지가 통째로 비기도 한다.
            #
            # **`read_committed` 로는 해결되지 않는다.** 그 격리 수준은 문장마다
            # 스냅샷을 새로 잡기 때문이다. `repeatable_read` 여야 트랜잭션 전체가
            # 같은 시점을 조회한다.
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
        """`item_ids` 가 None 이면 **현재 필터에 해당하는 항목 전체**를 대상으로 한다.

        헤더의 전체 선택 체크박스가 237개의 id 를 요청 본문에 싣지 않도록 하는
        장치다.

        **반대로 `item_ids` 가 있으면 필터를 적용하지 않는다.** 특정 항목만
        지정한 요청에 필터를 겹쳐 걸면, 압축 파일의 id 를 지정했는데도 기본값인
        `include_archives=false` 때문에 오류 없이 0건으로 처리된다. 설계에서
        두 방식을 나눈 이유가 그것이다.
        """
        if item_ids is not None:
            # 지정한 항목만 처리한다. 다만 어느 스캔에 속한 항목인지는 계속
            # 확인한다. 다른 스캔의 항목까지 바꿀 수 있으면 안 되기 때문이다.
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
            # **`total` 과 행 목록이 같은 시점을 조회해야 한다.** 두 문장을 그냥
            # 이어서 실행하면 문장마다 스냅샷이 새로 잡혀서, 그 사이에 다른 요청이
            # 행을 넣으면 총 4건이라고 하면서 목록은 3건인 응답이 나간다. 페이지
            # 경계에서는 2페이지가 통째로 비기도 한다.
            #
            # **`read_committed` 로는 해결되지 않는다.** 그 격리 수준은 문장마다
            # 스냅샷을 새로 잡기 때문이다. `repeatable_read` 여야 트랜잭션 전체가
            # 같은 시점을 조회한다.
            async with conn.transaction(isolation="repeatable_read"):
                total = await conn.fetchval(f"{_SCAN_COUNT}{where}", *params)
                rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_scan_of(row) for row in rows], int(total)

    async def delete(self, scan_id: int) -> bool:
        """**자식부터, 한 트랜잭션으로.** FK 가 없으므로 DB 가 대신 해 주지 않는다.

        나눠서 지우면 그 사이에서 중단됐을 때 주인 없는 항목이 남는다. 화면에는
        보이지 않으면서 DB 에는 계속 남아 있는 행이 된다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
            result = await conn.execute(_DELETE_SCAN, scan_id)
        return deleted_rows(result) > 0
