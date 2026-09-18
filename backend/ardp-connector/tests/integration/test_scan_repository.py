"""저장소 수준의 검사다. 한 번만 일어난 일이 덮이지 않는지 확인한다.

API 를 거치지 않는다. 여기서 확인하는 것은 SQL 자체의 성질이고,
그것은 Task 12 가 이 메서드를 부르기 전에 확정되어 있어야 한다.
"""

from __future__ import annotations

import asyncpg
import pytest

from src.drivers.base import ScannedItem
from src.enums import ScanStatus
from src.repositories.connections import ConnectionRepository
from src.repositories.scans import ScanRepository


@pytest.fixture()
async def scan(pool: asyncpg.Pool):
    connections = ConnectionRepository(pool)
    connection = await connections.insert(
        name="스캔 저장소 테스트",
        connection_type="ftp",
        direction_type="source",
        config={"host": "h", "port": 21, "base_path": "/", "username": "u"},
        secret=None,
        description="",
    )
    return ScanRepository(pool), await ScanRepository(pool).insert(
        connection_id=connection.connection_id, source_path="/"
    )


async def test_starting_twice_keeps_the_first_start_time(scan):
    """`started=True` 를 두 번 받아도 시작 시각은 처음 것이다.

    밀리면 소요 시간이 조용히 줄어들고, 아무도 그것을 알아차리지 못한다.
    """
    repository, created = scan

    first = await repository.set_status(created.scan_id, ScanStatus.RUNNING, started=True)
    second = await repository.set_status(created.scan_id, ScanStatus.RUNNING, started=True)

    assert first is not None and second is not None
    assert second.started_at == first.started_at


async def test_a_later_transition_does_not_erase_the_error(scan):
    """실패 이유를 적어 둔 뒤 상태만 바꾸는 호출이 그것을 지우면,
    화면은 failed 인데 이유가 빈 칸이 된다.

    **`queued → running → failed`** 순으로 옮긴다. `WHERE status IN
    ('queued', 'running')` (fix round 1) 이 붙은 뒤로 `failed` 에서 또
    `failed` 로 쓰는 호출은 0행을 반환한다(이미 끝난 상태라 기록할 차례가 아니다).
    이 테스트가 확인하려는 COALESCE 성질은 그 전, 아직 끝나지 않은 두 호출 사이에서도
    그대로다.
    """
    repository, created = scan

    await repository.set_status(
        created.scan_id, ScanStatus.RUNNING, error="원천이 안 붙는다", started=True
    )
    later = await repository.set_status(created.scan_id, ScanStatus.FAILED, finished=True)

    assert later is not None
    assert later.error == "원천이 안 붙는다"


async def test_a_finished_scan_cannot_be_written_again(scan):
    """**한 번만 일어난다는 것이 암묵적 가정이 아니라 SQL 이 강제하는 것이어야 한다.**

    `_SET_STATUS` 의 `COALESCE` 세 개(`error` · `started_at` · `finished_at`)는 먼저
    쓴 값이 남도록 되어 있다. 그것이 옳게 동작하는 근거가 한 `scan_id` 에 한 번만
    부른다는 것이었는데, 그 사실을 지키는 장치가 어디에도 없었다. 오늘은 참이지만
    `start()` 가 늘 새 행을 넣기 때문이다. 내일도 참이라는 보장이 없다.

    실제로 강제하는 것은 `WHERE status IN ('queued', 'running')` 이다. 끝난 스캔은
    조건에 안 걸려 0행이 되고, 그래서 `COALESCE` 가 두 번째 호출을 볼 일이 아예 없다.
    그 성질을 여기서 못 박는다.

    이것이 없으면 콜백과 폴링이 둘 다 전이를 시도할 때 이미 끝난 스캔이 뒤늦은 호출로
    덮인다. 화면에는 취소됨인데 항목은 다 들어와 있는 상태가 되고, 아무도 신고하지 않는다.
    """
    repository, created = scan

    await repository.set_status(created.scan_id, ScanStatus.RUNNING, started=True)
    done = await repository.set_status(created.scan_id, ScanStatus.DONE, finished=True)
    assert done is not None

    late = await repository.set_status(
        created.scan_id, ScanStatus.CANCELLED, error="뒤늦게 도착한 호출", finished=True
    )

    assert late is None, "끝난 스캔이 다시 쓰였다"

    unchanged = await repository.get(created.scan_id)
    assert unchanged is not None
    assert str(unchanged.status) == "done"
    assert unchanged.error is None
    assert unchanged.finished_at == done.finished_at


async def test_unknown_size_count_tracks_items_without_a_size(scan):
    """**`total_bytes` 는 모르는 크기를 0 으로 쳐서 더한 합계다.**

    postgres 커넥션의 뷰처럼 `size_bytes` 가 `None` 인 항목이 섞이면
    `total_bytes` 만 봐서는 몇 개가 그 안에 숨어 있는지 알 수 없다.
    `unknown_size_count` 가 그 개수를 따로 센다.
    """
    repository, created = scan

    items = [
        ScannedItem(
            source_path="/known.csv",
            name="known.csv",
            item_type="csv",
            size_bytes=100,
            modified_at=None,
        ),
        ScannedItem(
            source_path="/schema.v1",
            name="v1",
            item_type="view",
            size_bytes=None,
            modified_at=None,
        ),
        ScannedItem(
            source_path="/schema.v2",
            name="v2",
            item_type="view",
            size_bytes=None,
            modified_at=None,
        ),
    ]

    added, byte_total, unknown_size_count = await repository.insert_items(created.scan_id, items)

    assert added == 3
    assert byte_total == 100
    assert unknown_size_count == 2

    stored = await repository.get(created.scan_id)
    assert stored is not None
    assert stored.unknown_size_count == 2
