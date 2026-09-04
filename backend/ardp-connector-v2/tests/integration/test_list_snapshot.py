"""목록의 `total` 과 행 목록이 같은 시점을 조회하는지 확인한다.

두 쿼리를 그냥 이어서 쏘면 문장마다 스냅샷이 새로 뜬다. 사이에 다른 요청이 행을
하나 넣으면 총 4건이라고 하면서 목록은 3건인 응답이 나간다. 페이지 경계에서는
2페이지가 통째로 비기도 한다.

**`READ COMMITTED` 로 감싸도 해결되지 않는다.** 그 격리 수준은 문장마다 스냅샷을 새로
뜬다. `REPEATABLE READ` 여야 트랜잭션 전체가 한 순간을 본다. 놓치기 쉬운 자리라
검사로 못 박는다.
"""

from __future__ import annotations

from collections.abc import Callable

import asyncpg
import pytest

from connector.drivers.base import ScannedItem
from connector.repositories.connections import ConnectionRepository
from connector.repositories.scans import ScanRepository


async def _add_connection(pool: asyncpg.Pool, name: str) -> int:
    return int(
        await pool.fetchval(
            "INSERT INTO ardp.connections (name, connection_type, config) "
            "VALUES ($1, 'ftp', '{}'::jsonb) RETURNING connection_id",
            name,
        )
    )


def _intrude_after_counting(
    monkeypatch: pytest.MonkeyPatch, pool: asyncpg.Pool, insert: Callable[[], object]
) -> None:
    """세는 쿼리가 끝난 직후에 다른 커넥션이 행을 하나 넣도록 만든다.

    끼어드는 INSERT 를 `pool` 로 실행한다. 풀은 다른 커넥션을 내주므로 실제 동시
    쓰기가 된다. 같은 커넥션에서 넣으면 자기 트랜잭션 안이라 당연히 안 보이고,
    그러면 이 검사는 아무것도 증명하지 못한다.
    """
    real_fetchval = asyncpg.Connection.fetchval

    async def counted(self, query, *args, **kwargs):  # type: ignore[no-untyped-def]
        result = await real_fetchval(self, query, *args, **kwargs)
        if "count(*)" in query:
            await insert()
        return result

    monkeypatch.setattr(asyncpg.Connection, "fetchval", counted)


async def test_the_connection_list_total_matches_its_rows(
    pool: asyncpg.Pool, monkeypatch: pytest.MonkeyPatch
) -> None:
    for index in range(3):
        await _add_connection(pool, f"기존 {index}")

    _intrude_after_counting(monkeypatch, pool, lambda: _add_connection(pool, "끼어든 행"))

    rows, total = await ConnectionRepository(pool).list_page(size=50)

    assert total == len(rows), (
        f"total={total} 인데 행은 {len(rows)}개다. 두 쿼리가 다른 시점을 조회했다"
    )


async def test_the_scan_list_total_matches_its_rows(
    pool: asyncpg.Pool, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection_id = await _add_connection(pool, "스캔용")
    repository = ScanRepository(pool)
    for _ in range(3):
        await repository.insert(connection_id=connection_id, source_path="/")

    async def intrude() -> None:
        await repository.insert(connection_id=connection_id, source_path="/끼어든")

    _intrude_after_counting(monkeypatch, pool, intrude)

    rows, total = await repository.list_scans(size=50)

    assert total == len(rows), (
        f"total={total} 인데 행은 {len(rows)}개다. 두 쿼리가 다른 시점을 조회했다"
    )


async def test_the_scan_item_list_total_matches_its_rows(
    pool: asyncpg.Pool, monkeypatch: pytest.MonkeyPatch
) -> None:
    connection_id = await _add_connection(pool, "항목용")
    repository = ScanRepository(pool)
    scan = await repository.insert(connection_id=connection_id, source_path="/")

    def item(path: str) -> ScannedItem:
        return ScannedItem(
            source_path=path, name=path, item_type="csv", size_bytes=1, modified_at=None
        )

    await repository.insert_items(scan.scan_id, [item(f"/f{index}.csv") for index in range(3)])

    async def intrude() -> None:
        await repository.insert_items(scan.scan_id, [item("/끼어든.csv")])

    _intrude_after_counting(monkeypatch, pool, intrude)

    rows, total = await repository.list_items(scan.scan_id, size=50)

    assert total == len(rows), (
        f"total={total} 인데 행은 {len(rows)}개다. 두 쿼리가 다른 시점을 조회했다"
    )
