"""수집 저장소. 선점과 회수를 실제 Postgres 로 확인합니다.

FOR UPDATE SKIP LOCKED 를 이 서비스에서 처음 씁니다. 워커 여러 개가 같은
파일을 두 번 집지 않는다는 것은 실제로 동시에 돌려 봐야 알 수 있습니다.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from connector.domain import NewItem
from connector.enums import CollectErrorCode, ItemStatus
from connector.repositories.collections import CollectionRepository

pytestmark = pytest.mark.asyncio


async def test_accepting_the_same_request_twice_does_not_double_the_tickets(pool):
    """중복 제출이 티켓을 두 벌 만들지 않습니다.

    응답이 중간에 끊겨서 부르는 쪽이 다시 보내는 일이 실제로 생깁니다.
    """
    repo = CollectionRepository(pool)
    items = [NewItem("f-1", "/a.csv", "s3://b/a.csv")]

    cid, accepted, dup = await repo.create(
        job_connection_ref="jc-1", source_path="/", callback_url=None, items=items
    )
    assert (accepted, dup) == (1, 0)

    # 같은 collection 에 같은 file_ref 를 다시 넣는다
    accepted2, dup2 = await repo.add_items(cid, items)
    assert (accepted2, dup2) == (0, 1)


async def test_two_workers_never_claim_the_same_ticket(pool):
    """동시에 집어도 같은 티켓이 두 워커에 가지 않습니다."""
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem(f"f-{i}", f"/{i}.csv", f"s3://b/{i}.csv") for i in range(20)],
    )

    claimed = await asyncio.gather(
        *[repo.claim_one(job_connection_ref="jc-1", worker_id=f"w{i}") for i in range(20)]
    )
    ids = [c.ticket_id for c in claimed if c is not None]

    assert len(ids) == 20
    assert len(set(ids)) == 20, "같은 티켓을 두 워커가 집었다"


async def test_claiming_never_returns_another_connections_item(pool):
    """워커는 자기 커넥션의 항목만 집습니다."""
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    await repo.create(
        job_connection_ref="jc-2",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-2", "/b.csv", "s3://b/b.csv")],
    )

    got = await repo.claim_one(job_connection_ref="jc-2", worker_id="w1")

    assert got is not None
    assert got.file_ref == "f-2"


async def test_a_stale_claim_goes_back_to_the_queue(pool):
    """워커가 죽으면 그 항목이 영원히 running 으로 남지 않습니다.

    이것이 없으면 오케스트레이터가 영원히 기다리고 아무도 그 사실을 모릅니다.
    """
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="dead")
    assert item is not None

    # 워커가 죽은 상황을 만든다
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.collection_items SET claimed_at = $1 WHERE ticket_id = $2",
            datetime.now(UTC) - timedelta(minutes=30),
            item.ticket_id,
        )

    assert await repo.requeue_stale(older_than_minutes=5) == 1
    again = await repo.claim_one(job_connection_ref="jc-1", worker_id="alive")
    assert again is not None and again.ticket_id == item.ticket_id


async def test_a_refreshed_claim_is_not_requeued(pool):
    """살아 있는 워커의 항목은 회수되지 않습니다.

    3 시간짜리 파일이 중복 전송되지 않는 근거입니다.
    """
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="alive")
    assert item is not None

    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE ardp.collection_items SET claimed_at = $1 WHERE ticket_id = $2",
            datetime.now(UTC) - timedelta(minutes=30),
            item.ticket_id,
        )
    await repo.refresh_claims([item.ticket_id])

    assert await repo.requeue_stale(older_than_minutes=5) == 0


async def test_deferring_puts_the_item_back_with_a_delay(pool):
    """일시적 오류는 실패가 아니라 나중에 다시 하는 것입니다."""
    repo = CollectionRepository(pool)
    await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert item is not None

    await repo.defer(item.ticket_id, delay_seconds=300)

    assert await repo.claim_one(job_connection_ref="jc-1", worker_id="w2") is None


async def test_cancel_leaves_running_items_alone(pool):
    """전송 중인 것을 끊으면 스토리지에 잘린 파일이 남습니다."""
    repo = CollectionRepository(pool)
    cid, _, _ = await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem(f"f-{i}", f"/{i}.csv", f"s3://b/{i}.csv") for i in range(3)],
    )
    running = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert running is not None

    cancelled = await repo.cancel(cid)

    assert cancelled == 2
    async with pool.acquire() as conn:
        state = await conn.fetchval(
            "SELECT status FROM ardp.collection_items WHERE ticket_id = $1",
            running.ticket_id,
        )
    assert state == ItemStatus.RUNNING


async def test_a_reported_item_is_not_reported_again(pool):
    """같은 완료를 두 번 보내지 않습니다."""
    repo = CollectionRepository(pool)
    cid, _, _ = await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert item is not None
    await repo.mark_succeeded(
        item.ticket_id, output_uri="s3://b/a.csv", size_bytes=10, source_hash="sha256:x"
    )

    first = await repo.unreported(cid, limit=100)
    assert len(first) == 1
    await repo.mark_reported([r.ticket_id for r in first])

    assert await repo.unreported(cid, limit=100) == []


async def test_marking_succeeded_twice_does_not_double_count(pool):
    """같은 티켓에 mark_succeeded 를 두 번 불러도 집계가 한 번만 오릅니다.

    갱신이 늦어 회수된 워커가 사실 살아 있어서 전송을 마치면, 원래 워커와
    그 항목을 다시 집은 워커가 둘 다 mark_succeeded 를 부릅니다 (설계문서
    0002 6장). 파일을 두 번 쓰는 것은 안전하지만 집계까지 두 번 오르면
    GET /collections/{id} 의 숫자가 실제와 어긋납니다.
    """
    repo = CollectionRepository(pool)
    cid, _, _ = await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert item is not None

    await repo.mark_succeeded(
        item.ticket_id, output_uri="s3://b/a.csv", size_bytes=10, source_hash="sha256:x"
    )
    await repo.mark_succeeded(
        item.ticket_id, output_uri="s3://b/a.csv", size_bytes=10, source_hash="sha256:x"
    )

    collection = await repo.get(cid)
    assert collection is not None
    assert (collection.item_count, collection.succeeded_count) == (1, 1)


async def test_marking_failed_twice_does_not_double_count(pool):
    """같은 티켓에 mark_failed 를 두 번 불러도 집계가 한 번만 오릅니다."""
    repo = CollectionRepository(pool)
    cid, _, _ = await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="w1")
    assert item is not None

    await repo.mark_failed(item.ticket_id, code=CollectErrorCode.UNKNOWN, message="boom")
    await repo.mark_failed(item.ticket_id, code=CollectErrorCode.UNKNOWN, message="boom")

    collection = await repo.get(cid)
    assert collection is not None
    assert (collection.item_count, collection.failed_count) == (1, 1)


async def test_deferring_an_item_that_already_finished_does_not_revive_it(pool):
    """끝난 항목에 늦게 온 defer 가 그것을 큐로 되살리지 않습니다.

    mark_succeeded·mark_failed 와 같은 자리입니다. 갱신이 늦어 회수된 워커가
    사실 살아 있어서 뒤늦게 defer 를 부르면, 이미 succeeded 인 항목이 queued 로
    돌아갑니다 — succeeded_count 는 이미 올랐는데 그 파일을 한 번 더 옮기고,
    끝난 요청이 다시 도는 것으로 보입니다.

    **가드가 막지 «못하는» 것도 여기 적어 둔다** — 회수된 뒤 다른 워커가 이미
    집어서 status 가 다시 running 인 경우는 이 조건으로 못 가른다. 그것을
    가르려면 claimed_by 까지 봐야 하고, 그것은 mark_succeeded·mark_failed 도
    같이 가진 구멍이라 따로 다룬다.
    """
    repo = CollectionRepository(pool)
    cid, _, _ = await repo.create(
        job_connection_ref="jc-1",
        source_path="/",
        callback_url=None,
        items=[NewItem("f-1", "/a.csv", "s3://b/a.csv")],
    )
    item = await repo.claim_one(job_connection_ref="jc-1", worker_id="느린-워커")
    assert item is not None
    await repo.mark_succeeded(
        item.ticket_id, output_uri="s3://b/a.csv", size_bytes=10, source_hash="sha256:x"
    )

    await repo.defer(item.ticket_id, delay_seconds=300)

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT status, retry_count FROM ardp.collection_items WHERE ticket_id = $1",
            item.ticket_id,
        )
    assert (row["status"], row["retry_count"]) == (ItemStatus.SUCCEEDED, 0)
    collection = await repo.get(cid)
    assert collection is not None and collection.succeeded_count == 1
