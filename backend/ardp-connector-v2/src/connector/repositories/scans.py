"""스캔의 SQL. 값은 언제나 $n 이다."""

from __future__ import annotations

from collections.abc import Sequence

import asyncpg

from connector.domain import Scan, ScanItem
from connector.drivers.base import ScannedItem
from connector.enums import ScanStatus
from connector.repositories.sql import deleted_rows, like_safe

_INSERT = """
INSERT INTO ardp.scans (connection_id, source_path, status)
VALUES ($1, $2, $3)
RETURNING *
"""

_GET = "SELECT * FROM ardp.scans WHERE scan_id = $1"

#: **세 필드 다 「한 번 정해지면 안 바뀌는 것」이다.**
#: `error = $3` 로 두면 error 를 안 넘긴 호출이 이전 에러를 지운다 — 화면은
#: failed 인데 이유가 빈 칸이 된다. `started_at` 을 매번 now() 로 두면 두 번째
#: 호출에서 시작 시각이 밀리고 소요 시간이 조용히 줄어든다.
#: COALESCE 가 「이미 있으면 그대로」를 SQL 한 줄로 말한다.
#:
#: 그리고 **`WHERE` 에 상태 조건이 있다.** 이것을 쓰는 것은 러너뿐이고, 러너가
#: 쓰려는 순간 이미 «끝난» 상태(취소·중단)일 수 있다. 조건이 없으면 러너가
#: 사용자의 취소를 덮어쓰고 스캔을 끝까지 돌린다 — `_CANCEL` 을 조건부로 만든 것과
#: 같은 이유를 «반대 방향»에서 지킨다. 0행이면 「내 차례가 아니다」라는 뜻이다.
_SET_STATUS = """
UPDATE ardp.scans
SET status = $2,
    error = COALESCE($3, error),
    started_at  = COALESCE(started_at,  CASE WHEN $4 THEN now() END),
    finished_at = COALESCE(finished_at, CASE WHEN $5 THEN now() END),
    updated_at = now()
WHERE scan_id = $1 AND status IN ('queued', 'running')
RETURNING *
"""

#: 배치마다 «더한다». 덮어쓰면 동시에 도는 다른 배치의 결과를 지운다.
_BUMP = """
UPDATE ardp.scans
SET item_count = item_count + $2,
    total_bytes = total_bytes + $3,
    unknown_size_count = unknown_size_count + $4,
    updated_at = now()
WHERE scan_id = $1
"""

#: **`RETURNING` 이 「실제로 몇 개가 들어갔나」를 말한다.**
#: `ON CONFLICT DO NOTHING` 이 있으므로 넘긴 개수와 들어간 개수는 «다를 수 있다».
#: `len(items)` 로 세면 심링크 고리 같은 것이 같은 경로를 두 번 내보낼 때
#: `item_count` 가 실제 행 수보다 커진다 — 화면은 237개인데 목록엔 200개다.
#: `executemany` 는 행을 안 돌려주므로 `unnest` + `fetch` 로 쓴다.
#:
#: **`is_selected` 는 «보이는가»를 따라간다** — 압축이 아닌 것만 선택된 채로 시작한다.
#:
#: 압축 파일은 목록에서 기본으로 숨긴다(조회 필터, spec §7). 그런데 선택까지
#: 기본으로 켜 두면 화면은 파일 200개를 보여주면서 「선택 236개」라고 말하고,
#: **사용자가 한 번도 본 적 없는 36개가 선택된 채로 다음 단계에 넘어간다.**
#: 숨기는 것과 고르는 것이 어긋나면 보여주는 수와 실제가 영원히 안 맞는다.
#:
#: 기본이 「안 고름」이지 「못 고름」이 아니다 — 필터를 켜고 직접 고르면 된다.
#: 컬럼 기본값(`true`, spec §8)은 그대로 둔다. 「일반 항목은 선택된 채로 시작한다」는
#: 여전히 참이고, 여기서는 그 규칙에 압축이라는 예외를 «명시»할 뿐이다.
_INSERT_ITEMS = """
INSERT INTO ardp.scan_items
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

#: 기동할 때 한 번. 끊긴 스캔을 running 인 채로 두면 화면이 영원히 「스캔 중」을 보여준다.
#: **조건부 UPDATE «하나»로 정한다.** 읽고 나서 쓰면 그 사이에 러너가 done 을
#: 써 넣을 수 있고, 그러면 «끝난» 스캔이 취소로 덮인다. 화면에는 「취소됨」인데
#: 항목은 다 들어와 있는 상태가 된다 — 아무도 그것을 신고하지 않는다.
#: 조건을 SQL 에 두면 «먼저 반영되는 쪽»만 이긴다.
#:
#: **개수도 여기서 함께 0 으로 만든다.** 항목만 지우고 개수를 남기면 화면이
#: 「237개」라면서 목록은 빈 상태가 된다 (사용자 결정, spec §11).
_CANCEL = """
UPDATE ardp.scans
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
UPDATE ardp.scans
SET status = $1, error = $2, finished_at = now(), updated_at = now()
WHERE status IN ('queued', 'running')
"""

_ITEM_BASE = "SELECT * FROM ardp.scan_items"
_ITEM_COUNT = "SELECT count(*) AS total FROM ardp.scan_items"
_SELECTED_COUNT = "SELECT count(*) AS total FROM ardp.scan_items WHERE scan_id = $1 AND is_selected"
_SET_SELECTED = "UPDATE ardp.scan_items SET is_selected"

_SCAN_BASE = "SELECT * FROM ardp.scans"
_SCAN_COUNT = "SELECT count(*) AS total FROM ardp.scans"
_DELETE_ITEMS_OF_SCAN = "DELETE FROM ardp.scan_items WHERE scan_id = $1"
_DELETE_SCAN = "DELETE FROM ardp.scans WHERE scan_id = $1"

#: 러너가 취소를 알아차렸을 때 «마지막»으로 부른다 (spec §12). 취소 응답 자리가
#: 이미 지운 뒤에도, 배치 경계 사이의 틈으로 한 번 더 들어간 항목이 있을 수 있다.
#: 상태 조건이 없다 — 여기를 부르는 것은 이미 취소를 확인한 러너뿐이고,
#: 두 자리가 겹쳐 불러도 멱등이라 문제 없다.
_RESET_COUNTS = """
UPDATE ardp.scans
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
    """동적 조건은 «있는 것만» 덧붙인다."""
    clauses = ["scan_id = $1"]
    params: list[object] = [scan_id]

    if q:
        params.append(f"%{like_safe(q)}%")
        clauses.append(f"(name ILIKE ${len(params)} OR source_path ILIKE ${len(params)})")
    if not include_archives:
        # 「압축 파일 포함」은 스캔 옵션이 아니라 조회 필터다 (spec 7장).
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
        """한 배치를 한 트랜잭션으로. **`is_selected` 는 컬럼 목록에 없다** —
        기본값(`true`)에 맡긴다. 새 스캔의 항목은 전부 선택된 상태로 들어온다.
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
            # 크기를 모르는 항목의 개수. size_bytes 컬럼 자체는 null 로 남지만,
            # byte_total 은 그것을 0 으로 친 합계다 — 몇 개가 그 안에 숨어 있는지
            # 이 숫자가 없으면 화면 어디에도 안 남는다.
            unknown_size_count = sum(1 for row in inserted if row["size_bytes"] is None)
            # **같은 트랜잭션이어야 한다.** 여기서 갈라 놓고 사이에서 죽으면
            # item_count 가 실제 행 수와 어긋난 채로 남는다 — 그리고 그 어긋남은
            # 아무도 모른다. 「237개」라고 말하면 그것은 거짓말이다.
            await conn.execute(_BUMP, scan_id, added, byte_total, unknown_size_count)

        return added, byte_total, unknown_size_count

    async def cancel(self, scan_id: int) -> Scan | None:
        """취소되면 그 행을, 조건이 안 맞으면 `None` 을 돌려준다.

        `None` 은 「없다」와 「이미 끝났다」 둘 다다 — 그 둘을 가르는 것은
        서비스의 일이고, 여기서는 «조건부 UPDATE 가 이겼는가»만 답한다.

        **취소된 항목을 함께, 한 트랜잭션으로 지운다.** 나뉘면 사이에서 죽었을 때
        「개수는 0인데 항목은 남아 있다」류의 어긋난 상태가 생긴다. 조건부 UPDATE
        가 진 경우(이미 끝났거나 없음)는 지우지 않는다 — `done` 스캔의 항목까지
        지우면 안 된다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(_CANCEL, scan_id, str(ScanStatus.CANCELLED))
            if row is not None:
                await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
        return _scan_of(row) if row else None

    async def clear_items(self, scan_id: int) -> None:
        """이미 취소된 스캔에 슬쩍 들어간 항목을 지운다 (spec §12).

        취소는 협조적이라 러너가 취소를 알아차리기까지 배치가 한 번 더 들어갈
        수 있다 — `cancel()` 이 이미 지운 뒤에도. 상태 조건 없이 지운다. 여기를
        부르는 것은 이미 취소를 확인한 러너뿐이고, `cancel()` 과 겹쳐 불러도
        멱등이라 문제 없다. **여기가 부르지 않으면 취소한 스캔에 항목이 남을
        수 있다** — 그래서 러너 쪽에도 같은 정리를 둔다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
            await conn.execute(_RESET_COUNTS, scan_id)

    async def mark_orphans_interrupted(self) -> int:
        """기동할 때 «한 번». 끊긴 스캔을 `interrupted` 로 표시한다.

        **한 프로세스만 뜬다는 전제 위에 서 있다.** 여러 개가 뜨면 나중에 뜬 쪽이
        먼저 뜬 쪽의 «돌고 있는» 스캔을 끊긴 것으로 표시한다. 그 전제가 깨지는 날
        필요한 것은 임대(lease)와 심장박동이고, 그것은 지금 없다.

        **자동 재실행은 «하지 않는다».** 재개하면 파드가 여러 개일 때 같은 스캔을
        둘이 돌린다. 그것을 막으려면 선점이 필요하고, 그건 워커와 큐를 다시 부르는
        길이다. 사람이 「Scan 재실행」을 누르는 것이 지금 크기에 맞는 답이다.
        """
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                _MARK_ORPHANS,
                str(ScanStatus.INTERRUPTED),
                "프로세스가 재시작되어 스캔이 끊겼다 — 다시 실행한다",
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
            # **`total` 과 행이 «같은 순간»을 봐야 한다.** 그냥 이어서 쏘면 문장마다
            # 스냅샷이 새로 떠서, 사이에 다른 요청이 행을 넣으면 「총 4건」이라면서
            # 목록은 3건인 응답이 나간다. 페이지 경계에서는 2페이지가 통째로 비기도 한다.
            #
            # **`read_committed` 로는 안 고쳐진다** — 그 격리 수준은 문장마다 스냅샷을
            # 새로 뜬다. `repeatable_read` 여야 트랜잭션 전체가 한 순간을 본다.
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
        """`item_ids` 가 None 이면 **「지금 필터에 맞는 전부」**다.

        헤더의 전체 체크박스가 237개 id 를 요청 본문에 싣지 않게 하는 자리다.

        **반대로 `item_ids` 가 있으면 필터를 «안» 본다.** 「이것만」이라고 지목한
        요청에 필터를 겹쳐 걸면, 압축 파일의 id 를 집었는데 기본값
        `include_archives=false` 때문에 조용히 0건이 된다 — 오류도 없이.
        설계가 두 길을 가른 이유가 그것이다.
        """
        if item_ids is not None:
            # 지목한 것만. 「어느 스캔의 것인가」는 여전히 본다 — 다른 스캔의 항목을
            # 뒤집을 수 있으면 안 된다.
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
            # **`total` 과 행이 «같은 순간»을 봐야 한다.** 그냥 이어서 쏘면 문장마다
            # 스냅샷이 새로 떠서, 사이에 다른 요청이 행을 넣으면 「총 4건」이라면서
            # 목록은 3건인 응답이 나간다. 페이지 경계에서는 2페이지가 통째로 비기도 한다.
            #
            # **`read_committed` 로는 안 고쳐진다** — 그 격리 수준은 문장마다 스냅샷을
            # 새로 뜬다. `repeatable_read` 여야 트랜잭션 전체가 한 순간을 본다.
            async with conn.transaction(isolation="repeatable_read"):
                total = await conn.fetchval(f"{_SCAN_COUNT}{where}", *params)
                rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_scan_of(row) for row in rows], int(total)

    async def delete(self, scan_id: int) -> bool:
        """**자식부터, 한 트랜잭션으로.** FK 가 없으므로 DB 가 대신 해 주지 않는다.

        나눠서 지우면 사이에서 죽었을 때 주인 없는 항목이 남는다 —
        화면에는 안 보이고 DB 에는 영원히 있는 행이다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(_DELETE_ITEMS_OF_SCAN, scan_id)
            result = await conn.execute(_DELETE_SCAN, scan_id)
        return deleted_rows(result) > 0
