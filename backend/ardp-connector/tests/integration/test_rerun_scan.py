"""재실행은 새 행을 만들고, 같은 경로의 최근 스캔은 이어 쓴다 (spec 7장)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import asyncpg
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.api.app import create_app
from src.config import Settings
from tests.integration.conftest import FtpFixture


@pytest.fixture()
def tree(ftp_server: FtpFixture) -> FtpFixture:
    root = ftp_server.root
    (root / "customer_0.csv").write_bytes(b"a" * 100)
    (root / "customer_1.csv").write_bytes(b"b" * 100)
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


@pytest_asyncio.fixture()
async def connection_id(client: AsyncClient, tree: FtpFixture) -> int:
    created = await client.post(
        "/connections",
        json={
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
        },
    )
    return created.json()["connection_id"]


async def scan_once(client: AsyncClient, app: FastAPI, connection_id: int) -> int:
    started = await client.post("/scans", json={"connection_id": connection_id})
    await app.state.runner.wait_idle()
    return started.json()["scan_id"]


async def test_rerun_makes_a_new_scan_and_keeps_the_old_one(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """**옛 행을 갈아엎으면 그것을 쓴 Job 의 작업내역이 사라진다** (spec 7장)."""
    first = await scan_once(client, app, connection_id)

    response = await client.post(f"/scans/{first}/rerun")
    await app.state.runner.wait_idle()

    assert response.status_code == 202
    body = response.json()
    assert body["scan_id"] != first
    assert body["previous_scan_id"] == first
    # 옛 스캔이 그대로 남는다
    assert (await client.get(f"/scans/{first}")).status_code == 200


async def test_rerun_starts_with_everything_selected(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """**사용자 결정으로 이전 선택을 옮겨 담지 않는다** (spec 7장).

    이전 스캔에서 일부러 해제해 둔 항목이 있어도, 재실행한 스캔은 기본값을
    따라 전부 선택된 상태로 시작한다.
    """
    first = await scan_once(client, app, connection_id)
    await client.patch(f"/scans/{first}/items", json={"is_selected": False, "all": True})

    rerun = (await client.post(f"/scans/{first}/rerun")).json()
    await app.state.runner.wait_idle()

    items = (await client.get(f"/scans/{rerun['scan_id']}/items")).json()
    assert items["selected_count"] == 2


async def test_rerunning_a_running_scan_is_a_409(
    client: AsyncClient, pool: asyncpg.Pool, connection_id: int
):
    scan_id = await pool.fetchval(
        "INSERT INTO ardp.con_scans (connection_id, source_path, status) "
        "VALUES ($1::bigint, '/', 'running') RETURNING scan_id",
        connection_id,
    )

    response = await client.post(f"/scans/{scan_id}/rerun")

    assert response.status_code == 409
    assert response.json()["code"] == "scan_already_running"


async def test_rerunning_a_queued_scan_is_also_a_409(
    client: AsyncClient, pool: asyncpg.Pool, connection_id: int
):
    """아직 시작도 안 한 것을 다시 시키면 같은 경로에 대기 중인 스캔이 둘이 된다."""
    scan_id = await pool.fetchval(
        "INSERT INTO ardp.con_scans (connection_id, source_path, status) "
        "VALUES ($1::bigint, '/', 'queued') RETURNING scan_id",
        connection_id,
    )

    response = await client.post(f"/scans/{scan_id}/rerun")

    assert response.status_code == 409
    assert response.json()["code"] == "scan_already_running"


async def test_listing_scans_of_the_same_path_finds_the_recent_one(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """**이어 쓰기가 이 경로를 사용한다** (spec 7장).

    커넥션과 경로가 이미 특정되어 있으므로 어느 것이 내 스캔인지 헷갈릴 일이 없다.
    """
    scan_id = await scan_once(client, app, connection_id)

    body = (
        await client.get(
            "/scans",
            params={"connection_id": connection_id, "source_path": "/", "status": "done"},
        )
    ).json()

    assert body["total"] >= 1
    assert body["items"][0]["scan_id"] == scan_id
    # 화면이 2시간 전이라는 표시를 그리는 근거
    assert body["items"][0]["created_at"]


async def test_listing_with_an_unknown_status_is_a_422(client: AsyncClient):
    """빈 목록은 그런 스캔이 없다는 결과와 구분되지 않는다."""
    response = await client.get("/scans", params={"status": "dun"})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_query"


async def test_the_newest_scan_comes_first(client: AsyncClient, app: FastAPI, connection_id: int):
    await scan_once(client, app, connection_id)
    newest = await scan_once(client, app, connection_id)

    body = (await client.get("/scans", params={"connection_id": connection_id})).json()

    assert body["items"][0]["scan_id"] == newest


async def test_deleting_a_scan_takes_its_items(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """Source 설정 표에서 한 줄을 빼는 동작이다."""
    scan_id = await scan_once(client, app, connection_id)

    assert (await client.delete(f"/scans/{scan_id}")).status_code == 204
    assert (await client.get(f"/scans/{scan_id}")).status_code == 404
    assert (await client.get(f"/scans/{scan_id}/items")).status_code == 404


async def test_deleting_a_missing_scan_is_a_404(client: AsyncClient):
    assert (await client.delete("/scans/999999999")).status_code == 404


async def test_deleting_a_connection_takes_its_items_too(
    client: AsyncClient, app: FastAPI, connection_id: int, pool: asyncpg.Pool
):
    """**항목까지 지워졌는지는 화면에서 확인하지 않고** `scan_items` 를 직접 센다.

    FK 가 없으므로 커넥션 삭제가 스캔만 지우고 항목을 주인 없이 남기면
    화면에는 안 보이고 DB 에는 영원히 쌓인다.
    """
    scan_id = await scan_once(client, app, connection_id)
    before = await pool.fetchval(
        "SELECT count(*) FROM ardp.con_scan_items WHERE scan_id = $1::bigint", scan_id
    )
    assert before > 0

    assert (await client.delete(f"/connections/{connection_id}")).status_code == 204

    after = await pool.fetchval(
        "SELECT count(*) FROM ardp.con_scan_items WHERE scan_id = $1::bigint", scan_id
    )
    assert after == 0


async def test_listing_by_scan_id_returns_only_those(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """화면이 자기가 받은 `scan_id` 로만 조회하는 경로입니다.

    스캔을 요청한 쪽은 응답으로 `scan_id` 를 받습니다. 그것을 들고 있다가
    그 스캔들의 상태만 확인하면, 같은 커넥션을 다른 사용자가 스캔하고 있어도
    결과에 섞이지 않습니다.
    """
    mine_first = await scan_once(client, app, connection_id)
    someone_else = await scan_once(client, app, connection_id)
    mine_second = await scan_once(client, app, connection_id)

    body = (await client.get("/scans", params={"scan_id": f"{mine_first},{mine_second}"})).json()

    assert body["total"] == 2
    assert {item["scan_id"] for item in body["items"]} == {mine_first, mine_second}
    assert someone_else not in {item["scan_id"] for item in body["items"]}


async def test_listing_by_scan_id_combines_with_other_filters(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """다른 조건과 함께 쓰면 둘 다 만족하는 것만 나옵니다."""
    scan_id = await scan_once(client, app, connection_id)

    matched = (
        await client.get("/scans", params={"scan_id": str(scan_id), "status": "done"})
    ).json()
    missed = (
        await client.get("/scans", params={"scan_id": str(scan_id), "status": "queued"})
    ).json()

    assert matched["total"] == 1
    assert missed["total"] == 0


async def test_asking_for_too_many_scan_ids_is_a_422(client: AsyncClient):
    """한 번에 받을 수 있는 개수에 상한이 있습니다.

    상한이 없으면 요청 하나가 임의로 긴 `IN` 목록을 만들 수 있습니다.
    """
    too_many = ",".join(str(n) for n in range(1, 502))

    response = await client.get("/scans", params={"scan_id": too_many})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_query"


async def test_a_single_scan_id_needs_no_comma(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """하나만 조회할 때 콤마를 붙이지 않아도 됩니다."""
    scan_id = await scan_once(client, app, connection_id)

    body = (await client.get("/scans", params={"scan_id": str(scan_id)})).json()

    assert body["total"] == 1
    assert body["items"][0]["scan_id"] == scan_id


async def test_blank_entries_between_commas_are_ignored(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """`12,,13` 같은 형태를 오류로 다루지 않습니다.

    프론트가 목록을 조립하다 흔히 만드는 모양이고, 무엇을 요청했는지가
    분명하기 때문입니다.
    """
    first = await scan_once(client, app, connection_id)
    second = await scan_once(client, app, connection_id)

    body = (await client.get("/scans", params={"scan_id": f"{first},,{second},"})).json()

    assert body["total"] == 2


async def test_a_non_numeric_scan_id_is_a_422(client: AsyncClient):
    """숫자가 아닌 값이 섞이면 그것만 버리지 않고 요청 전체를 거절합니다.

    골라 쓰면 사용자는 세 건을 요청하고 두 건을 받고도 그 사실을 모릅니다.
    """
    response = await client.get("/scans", params={"scan_id": "12,abc,13"})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_query"


async def test_an_empty_scan_id_means_no_filter(
    client: AsyncClient, app: FastAPI, connection_id: int
):
    """빈 값은 전체를 뜻합니다. 다른 필터(`source_path=`)와 같은 규칙입니다."""
    await scan_once(client, app, connection_id)

    body = (await client.get("/scans", params={"scan_id": ""})).json()

    assert body["total"] >= 1
