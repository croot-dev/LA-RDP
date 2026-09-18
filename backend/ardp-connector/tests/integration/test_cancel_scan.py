"""취소는 즉시 반영되지 않고, 중단된 스캔은 interrupted 로 남는다 (spec 12장)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import asyncpg
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.api.app import create_app
from src.config import Settings
from src.drivers.base import ScannedItem
from src.drivers.ftp import FtpDriver
from src.enums import ScanStatus
from tests.integration.conftest import FtpFixture


@pytest_asyncio.fixture()
async def app(settings: Settings, pool: asyncpg.Pool) -> AsyncIterator[FastAPI]:
    built = create_app(settings)
    built.state.pool = pool
    async with built.router.lifespan_context(built):
        yield built


@pytest_asyncio.fixture()
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as opened:
        yield opened


async def make_scan(client: AsyncClient, app: FastAPI, ftp_server: FtpFixture) -> str:
    created = await client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "direction_type": "source",
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": "/",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    started = await client.post("/scans", json={"connection_id": created.json()["connection_id"]})
    await app.state.runner.wait_idle()
    return started.json()["scan_id"]


async def test_cancelling_a_finished_scan_is_rejected(
    client: AsyncClient, app: FastAPI, ftp_server: FtpFixture
):
    """이미 끝난 스캔을 취소하면 거절하고, done 을 cancelled 로 덮지 않는다.

    200 으로 답하면 화면이 취소에 성공한 것과 너무 늦어서 취소하지 못한 것을
    구분하지 못한다. 항목이 적은 원천은 스캔이 0.3초에 끝나므로 이 경우는 드문
    일이 아니다. 사용자가 버튼을 누르는 시간보다 스캔이 짧기 때문이다.
    """
    scan_id = await make_scan(client, app, ftp_server)

    response = await client.post(f"/scans/{scan_id}/cancel")

    assert response.status_code == 409
    assert response.json()["code"] == "scan_not_cancellable"
    # 거절이 행을 건드리면 안 된다. done 은 done 그대로여야 한다.
    assert (await client.get(f"/scans/{scan_id}")).json()["status"] == "done"


async def test_cancelling_a_queued_scan_marks_it_cancelled(
    client: AsyncClient, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """상태를 기록하기만 한다. 태스크를 강제 종료하면 절반만 쓰인 배치가 남는다."""
    created = await client.post(
        "/connections",
        json={
            "name": "가",
            "connection_type": "ftp",
            "direction_type": "source",
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": "/",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    # 러너를 안 태운 스캔을 직접 넣어 queued 로 붙잡아 둔다
    scan_id = await pool.fetchval(
        "INSERT INTO ardp.con_scans (connection_id, source_path, status) "
        "VALUES ($1::bigint, '/', 'queued') RETURNING scan_id",
        created.json()["connection_id"],
    )

    response = await client.post(f"/scans/{scan_id}/cancel")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["item_count"] == 0
    assert (await client.get(f"/scans/{scan_id}/items")).json()["items"] == []


async def test_cancelling_a_scan_still_waiting_for_a_slot_is_not_reverted_when_it_starts(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture, monkeypatch
):
    """**실제로 놓치기 쉬운 지점이다.** `max_concurrent_scans` 기본값이 4 라서
    5번째 스캔은 세마포어 앞에서 몇 분씩 기다릴 수 있다. 그동안 취소되면
    `queued` 에서 `cancelled` 로 바뀐다.
    슬롯이 나서 러너가 `set_status(RUNNING)` 을 쓸 때 그 취소를 덮으면 안 된다.

    `test_cancelling_a_queued_scan_marks_it_cancelled` 는 `queued` 행을 DB 에
    직접 넣어서 이 경로(`launch → 세마포어 → set_status(RUNNING)`)를 아예 안
    지나간다. 그래서 이 버그를 잡지 못한다. 여기서는 러너를 실제로 태운다.
    """
    gate = asyncio.Event()

    async def blocked_walk(self, config, secret, *, path, max_depth, timeout_seconds=10):
        await gate.wait()
        return
        yield  # pragma: no cover (이 줄이 있어야 async generator 가 된다)

    monkeypatch.setattr(FtpDriver, "walk", blocked_walk)

    tight_app = create_app(settings.model_copy(update={"max_concurrent_scans": 1}))
    tight_app.state.pool = pool

    async with tight_app.router.lifespan_context(tight_app):
        async with AsyncClient(
            transport=ASGITransport(app=tight_app), base_url="http://test"
        ) as client:
            created = await client.post(
                "/connections",
                json={
                    "name": "가",
                    "connection_type": "ftp",
                    "direction_type": "source",
                    "config": {
                        "host": ftp_server.host,
                        "port": ftp_server.port,
                        "base_path": "/",
                        "username": ftp_server.user,
                    },
                    "secret": ftp_server.password,
                },
            )
            connection_id = created.json()["connection_id"]

            # 첫 스캔이 하나뿐인 슬롯을 잡고 walk 안에서 멈춘다.
            first = await client.post("/scans", json={"connection_id": connection_id})
            assert first.json()["status"] == "queued"

            # 두 번째는 슬롯이 없어 세마포어 앞에서 기다린다. launch() 는
            # 태스크만 만들고 기다리지 않으므로 이 응답은 즉시 온다.
            second = await client.post("/scans", json={"connection_id": connection_id})
            assert second.json()["status"] == "queued"
            second_id = second.json()["scan_id"]

            # 기다리는 동안 취소한다.
            cancelled = await client.post(f"/scans/{second_id}/cancel")
            assert cancelled.status_code == 200
            assert cancelled.json()["status"] == "cancelled"

            # 슬롯을 놓아 첫 스캔을 끝내고, 두 번째가 러너를 실제로 통과하게 한다.
            gate.set()
            await tight_app.state.runner.wait_idle()

            after = await client.get(f"/scans/{second_id}")
            assert after.json()["status"] == "cancelled", (
                "러너가 취소를 덮어썼다. set_status(RUNNING) 이 상태를 확인하지 않았다"
            )
            assert after.json()["item_count"] == 0, (
                "덮였다가 되돌아온 것과 애초에 실행되지 않은 것은 다르다. 개수가 그것을 구분한다"
            )


async def test_cancelling_a_scan_that_never_yields_an_item_is_still_observed(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture, monkeypatch
):
    """M-4 사례다. 취소 확인이 flush() 안에만 있고 flush() 는 async for 안에서만
    불렸다. walk 이 항목을 하나도 안 내보내면 거기까지 오지 않는다.

    디렉터리만 있고 파일이 없는 원천을 뿌리로 스캔하면 취소를 눌러도 상태만
    바뀌고 원천에는 계속 요청이 간다. 이 테스트가 그 walk 을 흉내낸다.
    scan_flush_seconds 를 1초로 좁혀서, 항목이 안 와도 그 시간마다 제어가
    돌아오는지를 확인한다.
    """
    gate = asyncio.Event()

    async def stuck_walk(self, config, secret, *, path, max_depth, timeout_seconds=10):
        await gate.wait()
        return
        yield  # pragma: no cover (이 줄이 있어야 async generator 가 된다)

    monkeypatch.setattr(FtpDriver, "walk", stuck_walk)

    tight_app = create_app(settings.model_copy(update={"scan_flush_seconds": 1}))
    tight_app.state.pool = pool

    try:
        async with tight_app.router.lifespan_context(tight_app):
            async with AsyncClient(
                transport=ASGITransport(app=tight_app), base_url="http://test"
            ) as client:
                created = await client.post(
                    "/connections",
                    json={
                        "name": "가",
                        "connection_type": "ftp",
                        "direction_type": "source",
                        "config": {
                            "host": ftp_server.host,
                            "port": ftp_server.port,
                            "base_path": "/",
                            "username": ftp_server.user,
                        },
                        "secret": ftp_server.password,
                    },
                )
                connection_id = created.json()["connection_id"]

                started = await client.post("/scans", json={"connection_id": connection_id})
                scan_id = started.json()["scan_id"]

                cancelled = await client.post(f"/scans/{scan_id}/cancel")
                assert cancelled.status_code == 200
                assert cancelled.json()["status"] == "cancelled"

                # 고치기 전에는 walk 이 절대 제어를 안 돌려주므로 이 대기가
                # 끝나지 않는다. 그래서 상한을 둔다. 상한 안에 끝나지 않으면
                # 그 자체가 취소가 안 듣는다는 증거다.
                await asyncio.wait_for(tight_app.state.runner.wait_idle(), timeout=10)

                after = await client.get(f"/scans/{scan_id}")
                assert after.json()["status"] == "cancelled"
                assert after.json()["item_count"] == 0
    finally:
        gate.set()


async def test_cancelling_a_running_scan_deletes_items_even_if_one_more_batch_lands(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture, monkeypatch
):
    """**사용자 결정에 따라, 취소하면 그 스캔의 항목을 지운다** (spec §11).

    취소 요청을 받는 자리가 그때까지 쌓인 항목을 즉시 지우지만, 러너는
    협조적이라 그 사이에 배치 하나가 더 들어갈 수 있다(§12). `walk` 을 두
    항목 사이에서 멈춰 세워 그 틈을 실제로 만든다. 첫 항목이 flush 된 뒤,
    취소를 부른 다음에야 두 번째 항목을 내보낸다. 러너가 취소를
    알아차린 자리(`_ScanCancelled`)가 그 항목까지 지워야 한다.
    """
    first_flushed = asyncio.Event()
    resume = asyncio.Event()

    async def walk_around_the_cancel(self, config, secret, *, path, max_depth, timeout_seconds=10):
        yield ScannedItem(
            source_path="/a.csv", name="a.csv", item_type="csv", size_bytes=1, modified_at=None
        )
        # _drain 이 위 항목을 flush 한 뒤에야 다음 anext() 로 여기까지 온다.
        first_flushed.set()
        await resume.wait()
        yield ScannedItem(
            source_path="/b.csv", name="b.csv", item_type="csv", size_bytes=1, modified_at=None
        )

    monkeypatch.setattr(FtpDriver, "walk", walk_around_the_cancel)

    # 배치 크기를 1로 좁혀 항목 하나마다 flush 되게 한다. 그래야 첫 항목이
    # 이미 커밋됐고 취소한 뒤에 두 번째 항목이 들어오는 순서를 확실히 만든다.
    tight_app = create_app(settings.model_copy(update={"scan_batch_size": 1}))
    tight_app.state.pool = pool

    async with tight_app.router.lifespan_context(tight_app):
        async with AsyncClient(
            transport=ASGITransport(app=tight_app), base_url="http://test"
        ) as client:
            created = await client.post(
                "/connections",
                json={
                    "name": "가",
                    "connection_type": "ftp",
                    "direction_type": "source",
                    "config": {
                        "host": ftp_server.host,
                        "port": ftp_server.port,
                        "base_path": "/",
                        "username": ftp_server.user,
                    },
                    "secret": ftp_server.password,
                },
            )
            connection_id = created.json()["connection_id"]

            started = await client.post("/scans", json={"connection_id": connection_id})
            scan_id = started.json()["scan_id"]

            # 첫 항목이 실제로 저장된 뒤에 취소한다. 취소 응답 자리가 지금
            # 있는 것을 지우는 경로를 통과하게 한다.
            await asyncio.wait_for(first_flushed.wait(), timeout=5)
            mid_flight = await pool.fetchval(
                "SELECT item_count FROM ardp.con_scans WHERE scan_id = $1", int(scan_id)
            )
            assert mid_flight == 1, "취소 전에 첫 항목이 저장되어 있어야 이 테스트가 뜻이 있다"

            cancelled = await client.post(f"/scans/{scan_id}/cancel")
            assert cancelled.status_code == 200
            body = cancelled.json()
            assert body["status"] == "cancelled"
            assert body["item_count"] == 0
            assert body["total_bytes"] == 0

            # 이제 두 번째 항목을 내보낸다. 취소가 반영된 뒤에 들어가는 배치다.
            resume.set()
            await tight_app.state.runner.wait_idle()

            after = await client.get(f"/scans/{scan_id}")
            assert after.json()["status"] == "cancelled"
            assert after.json()["item_count"] == 0
            assert after.json()["total_bytes"] == 0
            items = await client.get(f"/scans/{scan_id}/items")
            assert items.json()["items"] == [], "취소 뒤에 들어간 배치가 남아 있다"


async def test_cancelling_an_already_cancelled_scan_is_a_no_op(
    client: AsyncClient, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """**멱등이다.** 두 번 눌러도, 겹쳐 불러도 문제가 없다 (spec §12).

    이미 `cancelled` 인 것만 200 이다. `done` · `failed` · `interrupted` 는 409 로
    거절한다. 앞의 경우는 요청한 상태가 이미 된 것이고 뒤의 경우는 요청한 것을
    하지 못하는 것이라서, 사용자에게 안내할 내용이 서로 다르다.
    """
    created = await client.post(
        "/connections",
        json={
            "name": "가",
            "connection_type": "ftp",
            "direction_type": "source",
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": "/",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    scan_id = await pool.fetchval(
        "INSERT INTO ardp.con_scans (connection_id, source_path, status) "
        "VALUES ($1::bigint, '/', 'queued') RETURNING scan_id",
        created.json()["connection_id"],
    )

    first = await client.post(f"/scans/{scan_id}/cancel")
    assert first.status_code == 200
    assert first.json()["status"] == "cancelled"

    second = await client.post(f"/scans/{scan_id}/cancel")

    assert second.status_code == 200
    assert second.json()["status"] == "cancelled"
    assert second.json()["item_count"] == 0
    assert (await client.get(f"/scans/{scan_id}/items")).json()["items"] == []


async def test_shutting_down_marks_a_running_scan_interrupted(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture, monkeypatch
):
    """M-7 사례다. lifespan 이 풀을 닫기만 하고 진행 중인 스캔을 그대로 두면, 다음
    flush() 가 닫힌 풀에서 실패하고 그 행은 running 인 채로 영원히 남는다.

    lifespan 은 풀을 닫기 전에 러너를 멈춰 세운다. 진행 중이던 스캔은
    interrupted 로 남고, 그것은 사용자가 누른 취소(cancelled)와는 다른
    사건이다.

    이 테스트가 꽂아 준 pool 은 lifespan 이 닫지 않는다(owns_pool 이 거짓이다)
    그래서 lifespan 컨텍스트를 벗어난 뒤에도 같은 pool 로 행을 읽을 수 있다.
    """
    gate = asyncio.Event()

    async def stuck_walk(self, config, secret, *, path, max_depth, timeout_seconds=10):
        await gate.wait()
        return
        yield  # pragma: no cover (이 줄이 있어야 async generator 가 된다)

    monkeypatch.setattr(FtpDriver, "walk", stuck_walk)

    tight_app = create_app(
        settings.model_copy(update={"scan_flush_seconds": 1, "scan_shutdown_grace_seconds": 5})
    )
    tight_app.state.pool = pool

    try:
        async with tight_app.router.lifespan_context(tight_app):
            async with AsyncClient(
                transport=ASGITransport(app=tight_app), base_url="http://test"
            ) as client:
                created = await client.post(
                    "/connections",
                    json={
                        "name": "가",
                        "connection_type": "ftp",
                        "direction_type": "source",
                        "config": {
                            "host": ftp_server.host,
                            "port": ftp_server.port,
                            "base_path": "/",
                            "username": ftp_server.user,
                        },
                        "secret": ftp_server.password,
                    },
                )
                connection_id = created.json()["connection_id"]

                started = await client.post("/scans", json={"connection_id": connection_id})
                scan_id = started.json()["scan_id"]
            # lifespan 컨텍스트를 벗어난다. 이것이 종료 시점이다. finally 가
            # runner.stop() 을 부르고, 그 안에서 스캔이 scan_flush_seconds 마다
            # 종료 신호를 확인해 스스로 INTERRUPTED 를 남긴 뒤 끝나기를 기다린다.

        row = await pool.fetchrow(
            "SELECT status FROM ardp.con_scans WHERE scan_id = $1", int(scan_id)
        )
        assert row is not None
        assert row["status"] == "interrupted"
    finally:
        gate.set()


async def test_cancelling_a_missing_scan_is_a_404(client: AsyncClient):
    response = await client.post("/scans/999999999/cancel")

    assert response.status_code == 404


async def test_starting_up_marks_orphaned_scans_interrupted(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """**끊긴 스캔을 running 인 채로 두지 않는다.**

    두면 화면이 계속 스캔 중으로 표시한다. 조용한 실패다.
    화면은 interrupted 상태에 Scan 재실행 버튼을 보여준다.
    """
    first = create_app(settings)
    first.state.pool = pool
    async with first.router.lifespan_context(first):
        async with AsyncClient(
            transport=ASGITransport(app=first), base_url="http://test"
        ) as client:
            created = await client.post(
                "/connections",
                json={
                    "name": "가",
                    "connection_type": "ftp",
                    "direction_type": "source",
                    "config": {
                        "host": ftp_server.host,
                        "port": ftp_server.port,
                        "base_path": "/",
                        "username": ftp_server.user,
                    },
                    "secret": ftp_server.password,
                },
            )
            # 프로세스가 죽은 상황을 흉내낸다. running 인 채로 남은 행이다
            scan_id = await pool.fetchval(
                "INSERT INTO ardp.con_scans (connection_id, source_path, status) "
                "VALUES ($1::bigint, '/', 'running') RETURNING scan_id",
                created.json()["connection_id"],
            )

    # 다시 뜬다
    second = create_app(settings)
    second.state.pool = pool
    async with second.router.lifespan_context(second):
        async with AsyncClient(
            transport=ASGITransport(app=second), base_url="http://test"
        ) as client:
            found = await client.get(f"/scans/{scan_id}")

    assert found.json()["status"] == str(ScanStatus.INTERRUPTED)


async def test_startup_does_not_touch_finished_scans(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture, app: FastAPI
):
    """done 을 interrupted 로 만들면 멀쩡한 결과가 중단된 것으로 바뀐다."""
    client_app = app
    async with AsyncClient(
        transport=ASGITransport(app=client_app), base_url="http://test"
    ) as client:
        scan_id = await make_scan(client, client_app, ftp_server)

    restarted = create_app(settings)
    restarted.state.pool = pool
    async with restarted.router.lifespan_context(restarted):
        async with AsyncClient(
            transport=ASGITransport(app=restarted), base_url="http://test"
        ) as client:
            assert (await client.get(f"/scans/{scan_id}")).json()["status"] == "done"
