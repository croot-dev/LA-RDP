"""스캔이 실제로 돌아 항목이 쌓인다 (spec 12장)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

import asyncpg
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.api.app import create_app
from src.config import Settings
from src.repositories.scans import ScanRepository
from tests.integration.conftest import FtpFixture

#: 백그라운드 태스크를 기다려야 하므로 **비동기 클라이언트**를 쓴다.
#: TestClient 는 자기 이벤트 루프를 따로 돌려서 runner 의 태스크를 못 기다린다.


@pytest.fixture()
def tree(ftp_server: FtpFixture) -> FtpFixture:
    root = ftp_server.root
    (root / "customer_2026_07.csv").write_bytes(b"a" * 100)
    (root / "archive_2025.zip").write_bytes(b"b" * 50)
    return ftp_server


@pytest_asyncio.fixture()
async def app(settings: Settings, pool: asyncpg.Pool, tree: FtpFixture) -> AsyncIterator[FastAPI]:
    built = create_app(settings)
    built.state.pool = pool
    async with built.router.lifespan_context(built):
        yield built


@pytest_asyncio.fixture()
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as opened:
        yield opened


async def make_connection(client: AsyncClient, tree: FtpFixture, **over) -> int:
    payload = {
        "name": "고객상담 NAS",
        "connection_type": "ftp",
        "direction_type": "source",
        "config": {
            "host": tree.host,
            "port": tree.port,
            "base_path": "/",
            "username": tree.user,
        },
        "secret": tree.password,
    }
    payload.update(over)
    created = await client.post("/connections", json=payload)
    assert created.status_code == 201, created.text
    return created.json()["connection_id"]


async def run_scan(client: AsyncClient, app: FastAPI, connection_id: int) -> dict:
    started = (await client.post("/scans", json={"connection_id": connection_id})).json()
    await app.state.runner.wait_idle()
    return (await client.get(f"/scans/{started['scan_id']}")).json()


async def test_a_scan_finishes_and_counts_what_it_saw(
    client: AsyncClient, app: FastAPI, tree: FtpFixture
):
    connection_id = await make_connection(client, tree)

    scan = await run_scan(client, app, connection_id)

    assert scan["status"] == "done"
    assert scan["item_count"] == 2
    assert scan["total_bytes"] == 150
    assert scan["finished_at"] is not None


#: 원천이 옮겨 가거나 포트가 막혀서 못 쓰게 된 커넥션이다. **API 로는 못 만든다** —
#: 등록도 수정도 실제로 붙어 보기 때문이다. 그래서 저장소를 지나 SQL 로 직접 넣는다.
_UNREACHABLE = {"host": "127.0.0.1", "port": 1, "base_path": "/", "username": "u"}


async def break_the_stored_source(pool: asyncpg.Pool, connection_id: int) -> None:
    await pool.execute(
        "UPDATE ardp.con_connections SET config = $2::jsonb WHERE connection_id = $1::bigint",
        connection_id,
        json.dumps(_UNREACHABLE),
    )


async def test_a_broken_source_fails_and_says_why(
    client: AsyncClient, app: FastAPI, pool: asyncpg.Pool, tree: FtpFixture
):
    """**failed 는 원천에 문제가 있다는 뜻이며** 접속 정보를 고쳐야 한다 (spec 7장).

    등록은 실제로 붙어 봐야 통과하므로 붙는 값으로 만든 뒤에 고장 낸다.
    """
    connection_id = await make_connection(client, tree, name="백업 NAS")
    await break_the_stored_source(pool, connection_id)

    scan = await run_scan(client, app, connection_id)

    assert scan["status"] == "failed"
    assert scan["error"]


async def test_progress_is_added_not_overwritten(
    client: AsyncClient, app: FastAPI, tree: FtpFixture
):
    """배치마다 값을 더한다. 덮어쓰면 동시에 실행 중인 배치의 결과가 사라진다."""
    connection_id = await make_connection(client, tree)

    first = await run_scan(client, app, connection_id)
    second = await run_scan(client, app, connection_id)

    assert first["item_count"] == second["item_count"] == 2


async def test_the_item_cap_stops_the_scan_loudly(
    settings: Settings, pool: asyncpg.Pool, tree: FtpFixture
):
    """**조용히 잘라내고 2개라고 응답하면 그것은 거짓 정보다** (spec 5장)."""
    tight_app = create_app(settings.model_copy(update={"scan_max_items": 1}))
    tight_app.state.pool = pool

    async with tight_app.router.lifespan_context(tight_app):
        async with AsyncClient(
            transport=ASGITransport(app=tight_app), base_url="http://test"
        ) as client:
            connection_id = await make_connection(client, tree, name="가")

            scan = await run_scan(client, tight_app, connection_id)

            assert scan["status"] == "failed"
            assert "상한" in scan["error"]


async def test_a_scan_deleted_mid_run_stops_touching_the_source(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture, monkeypatch
):
    """**행이 지워진 것도 멈추라는 뜻이다.** 결과를 기록할 곳이 없는데 고객의
    원천에 계속 요청할 이유가 없다. 지워진 것과 취소된 것은 여기서 같은 뜻이다.
    """
    for i in range(4):
        (ftp_server.root / f"file_{i}.csv").write_bytes(b"a")

    tight_app = create_app(settings.model_copy(update={"scan_batch_size": 1}))
    tight_app.state.pool = pool

    calls = 0
    original = ScanRepository.insert_items

    async def spy(self, scan_id, items):
        nonlocal calls
        calls += 1
        result = await original(self, scan_id, items)
        if calls == 1:
            # 사용자가 스캔 도중에 이 Source 를 지웠다고 흉내낸다.
            await pool.execute("DELETE FROM ardp.con_scans WHERE scan_id = $1", scan_id)
        return result

    monkeypatch.setattr(ScanRepository, "insert_items", spy)

    async with tight_app.router.lifespan_context(tight_app):
        async with AsyncClient(
            transport=ASGITransport(app=tight_app), base_url="http://test"
        ) as client:
            connection_id = await make_connection(client, ftp_server, name="다")
            await client.post("/scans", json={"connection_id": connection_id})
            await tight_app.state.runner.wait_idle()

    assert calls == 1, "행이 지워진 뒤에도 다음 배치를 넣으려 했다. 원천에 계속 요청한 것이다"


async def test_hitting_the_ceiling_still_keeps_what_was_already_seen(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """**본 것은 버리지 않는다.**

    상한에 걸리면 스캔은 FAILED 로 끝난다. 그것과 이미 버퍼에 담긴 것을 기록하는지는
    다른 문제다. 그냥 raise 하면 최대 batch_size - 1 개가 흔적 없이 사라진다.
    """
    for i in range(5):
        (ftp_server.root / f"file_{i}.csv").write_bytes(b"a")

    tight_app = create_app(settings.model_copy(update={"scan_max_items": 3, "scan_batch_size": 10}))
    tight_app.state.pool = pool

    async with tight_app.router.lifespan_context(tight_app):
        async with AsyncClient(
            transport=ASGITransport(app=tight_app), base_url="http://test"
        ) as client:
            connection_id = await make_connection(client, ftp_server, name="나")

            scan = await run_scan(client, tight_app, connection_id)

            assert scan["status"] == "failed"
            assert "상한" in scan["error"]
            assert scan["item_count"] != 0
