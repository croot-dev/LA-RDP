"""항목 목록과 선택 (spec 11장)."""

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
    for index in range(3):
        (root / f"customer_{index}.csv").write_bytes(b"a" * 100)
    (root / "archive_2025.zip").write_bytes(b"b" * 50)
    (root / "invoice_100%.csv").write_bytes(b"c" * 10)
    (root / "final_report.csv").write_bytes(b"d" * 10)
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
async def scan_id(client: AsyncClient, app: FastAPI, tree: FtpFixture) -> int:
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
    started = await client.post("/scans", json={"connection_id": created.json()["connection_id"]})
    await app.state.runner.wait_idle()
    return started.json()["scan_id"]


async def test_archives_are_hidden_by_default(client: AsyncClient, scan_id: int):
    """압축 파일 포함 여부는 **조회 필터**다. 값을 바꾸면 다시 스캔하지 않아도
    즉시 반영된다 (spec 7장)."""
    body = (await client.get(f"/scans/{scan_id}/items")).json()

    assert body["total"] == 5
    assert "archive_2025.zip" not in {item["name"] for item in body["items"]}


async def test_hidden_archives_do_not_start_out_selected(client: AsyncClient, scan_id: int):
    """**보이지 않는 것은 선택하지 않습니다.**

    압축 파일은 목록에서 기본으로 숨깁니다. 그런데 선택은 기본으로 켜져 있었습니다.
    그래서 화면은 파일 5개를 보여주면서 선택 6개라고 표시했고, 사용자가 한 번도
    본 적 없는 항목이 선택된 채로 다음 단계에 넘어갔습니다.

    숨기는 것과 고르는 것이 어긋나면 화면이 보여주는 수와 실제가 영원히 안 맞습니다.
    """
    body = (await client.get(f"/scans/{scan_id}/items")).json()

    assert body["total"] == 5, "압축은 기본 목록에서 빠진다"
    assert body["selected_count"] == 5, (
        f"보이는 5개만 선택돼 있어야 한다. selected_count={body['selected_count']}"
    )


async def test_an_archive_can_still_be_picked_on_purpose(client: AsyncClient, scan_id: int):
    """기본값이 선택하지 않는 것일 뿐 선택할 수 없는 것은 아닙니다.

    압축을 쓰려는 사용자는 필터를 켜고 직접 고릅니다. 그 길이 막히면 A안은
    압축 파일을 아예 쓸 수 없게 되어 버립니다.
    """
    listed = (await client.get(f"/scans/{scan_id}/items", params={"include_archives": True})).json()
    archive = next(item for item in listed["items"] if item["name"] == "archive_2025.zip")
    assert archive["is_selected"] is False

    changed = await client.patch(
        f"/scans/{scan_id}/items",
        json={"is_selected": True, "item_ids": [archive["item_id"]]},
    )

    assert changed.status_code == 200
    assert changed.json()["selected_count"] == 6


async def test_including_archives_shows_them_without_rescanning(client: AsyncClient, scan_id: int):
    body = (await client.get(f"/scans/{scan_id}/items", params={"include_archives": True})).json()

    assert body["total"] == 6
    assert "archive_2025.zip" in {item["name"] for item in body["items"]}


async def test_the_response_shape_is_the_same_for_every_type(client: AsyncClient, scan_id: int):
    """컬럼이 여섯으로 공통이라 유형과 무관하게 같다 (spec 11장)."""
    item = (await client.get(f"/scans/{scan_id}/items")).json()["items"][0]

    assert set(item) == {
        "item_id",
        "source_path",
        "name",
        "item_type",
        "size_bytes",
        "modified_at",
        "is_archive",
        "is_selected",
    }


async def test_selecting_everything_that_matches_the_filter(client: AsyncClient, scan_id: int):
    """**헤더의 전체 체크박스가 237개 id 를 본문에 싣지 않는다** (spec 11장)."""
    response = await client.patch(
        f"/scans/{scan_id}/items", json={"is_selected": True, "all": True}
    )

    # 기본 목록은 압축 파일을 숨기므로 전체 선택은 그 5개만 다시 선택한다.
    # 압축 파일은 처음부터 선택돼 있지 않으므로 스캔 전체 집계도 5다. 화면이 보여주는
    # 수와 실제가 같다.
    assert response.json() == {"changed": 5, "selected_count": 5}


async def test_selected_count_comes_with_the_page(client: AsyncClient, scan_id: int):
    """목업의 선택 236개에 해당한다. 페이지 안에서는 셀 수 없다."""
    await client.patch(f"/scans/{scan_id}/items", json={"is_selected": True, "all": True})

    body = (await client.get(f"/scans/{scan_id}/items", params={"size": 1})).json()

    assert len(body["items"]) == 1
    # 페이지에는 1개만 있지만 집계는 스캔 전체다. 압축은 안 골라져 있으므로 5다.
    assert body["selected_count"] == 5


async def test_unselecting_one_by_id(client: AsyncClient, scan_id: int):
    await client.patch(f"/scans/{scan_id}/items", json={"is_selected": True, "all": True})
    first = (await client.get(f"/scans/{scan_id}/items")).json()["items"][0]

    response = await client.patch(
        f"/scans/{scan_id}/items",
        json={"is_selected": False, "item_ids": [first["item_id"]]},
    )

    assert response.json() == {"changed": 1, "selected_count": 4}


async def test_select_all_respects_the_search(client: AsyncClient, scan_id: int):
    """현재 필터에 맞는 항목 전체다. 화면이 보고 있는 것과 같아야 한다."""
    response = await client.patch(
        f"/scans/{scan_id}/items", json={"is_selected": True, "all": True, "q": "customer_0"}
    )

    assert response.json()["changed"] == 1


async def test_a_bare_body_does_not_select_everything(client: AsyncClient, scan_id: int):
    """**가장 큰 동작이 가장 적게 적은 요청의 기본값이면 안 된다.**

    `{"is_selected": true}` 만 오면 대상이 없다. 그것을 전체로 읽으면
    본문이 잘려 도착한 요청 하나가 237개를 통째로 바꾼다.
    """
    response = await client.patch(f"/scans/{scan_id}/items", json={"is_selected": True})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


async def test_giving_both_targets_is_also_refused(client: AsyncClient, scan_id: int):
    """무엇을 의도했는지 우리가 정할 일이 아니다."""
    page = (await client.get(f"/scans/{scan_id}/items")).json()

    response = await client.patch(
        f"/scans/{scan_id}/items",
        json={"is_selected": True, "all": True, "item_ids": [page["items"][0]["item_id"]]},
    )

    assert response.status_code == 422


async def test_a_wildcard_in_the_search_is_a_literal(client: AsyncClient, scan_id: int):
    """`%` 와 `_` 는 사용자가 입력한 글자이지 ILIKE 의 문법이 아니다.

    막지 않으면 `100%` 를 친 사람이 전부를 받는다. 파라미터 바인딩은 주입을
    막지 와일드카드를 막지 않는다. 그것은 값이 아니라 패턴의 문법이기 때문이다.
    """
    everything = (await client.get(f"/scans/{scan_id}/items")).json()["total"]
    assert everything > 1, "빈 집합 위에서 통과하지 않게"

    matched = (await client.get(f"/scans/{scan_id}/items", params={"q": "%"})).json()

    assert matched["total"] < everything, "% 가 와일드카드로 살아 전부를 받았다"


async def test_searching_looks_at_the_path_too(client: AsyncClient, scan_id: int):
    body = (await client.get(f"/scans/{scan_id}/items", params={"q": "customer"})).json()

    assert body["total"] == 3


async def test_items_of_a_missing_scan_is_a_404(client: AsyncClient):
    response = await client.get("/scans/999999999/items")

    assert response.status_code == 404


async def test_picking_an_archive_by_id_works_without_asking_for_archives(
    client: AsyncClient, scan_id: int
):
    """**특정 항목만 지정한 요청에 필터를 겹쳐 걸지 않는다.**

    압축 파일은 기본 목록에서 숨는다. 그렇다고 이 id 를 선택하라는 요청이
    조용히 0건이 되면, 사용자는 눌렀는데 아무 일도 안 일어난 것만 본다.
    """
    archives = (
        await client.get(f"/scans/{scan_id}/items", params={"include_archives": True})
    ).json()["items"]
    archive = next(item for item in archives if item["is_archive"])

    response = await client.patch(
        f"/scans/{scan_id}/items",
        json={"is_selected": True, "item_ids": [archive["item_id"]]},
    )

    assert response.status_code == 200
    assert response.json()["changed"] == 1, "지목한 id 가 필터에 걸려 사라졌다"


async def test_searching_for_a_literal_percent_finds_it(client: AsyncClient, scan_id: int):
    """이스케이프가 값을 지워 버리는 것도 실패다. 찾지 못하면 검색 결과가 사실과 다르다."""
    found = (await client.get(f"/scans/{scan_id}/items", params={"q": "%"})).json()

    assert found["total"] == 1
    assert "%" in found["items"][0]["name"]


async def test_the_selected_count_does_not_shrink_when_you_search(
    client: AsyncClient, scan_id: int
):
    """머리말의 N개 선택됨은 스캔 전체의 수다.

    검색할 때마다 흔들리면 사용자는 선택이 풀린 줄 안다.
    """
    await client.patch(f"/scans/{scan_id}/items", json={"is_selected": True, "all": True})
    everything = (await client.get(f"/scans/{scan_id}/items")).json()

    narrowed = (await client.get(f"/scans/{scan_id}/items", params={"q": "customer_0"})).json()

    assert narrowed["total"] < everything["total"], "빈 집합 위에서 통과하지 않게"
    assert narrowed["selected_count"] == everything["selected_count"]


async def test_flipping_another_scans_item_id_does_nothing(
    client: AsyncClient, app: FastAPI, scan_id: int, tree: FtpFixture
):
    """다른 스캔의 항목 id 를 보내도 바뀌지 않는다. `scan_id` 가 여전히 AND 로 붙는다.

    Major 를 고치면서 `scan_id = $1` 을 빠뜨려도 아무것도 안 빨개지면 안 된다.
    """
    other_connection = await client.post(
        "/connections",
        json={
            "name": "고객상담 NAS 2",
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
    other_scan = await client.post(
        "/scans", json={"connection_id": other_connection.json()["connection_id"]}
    )
    await app.state.runner.wait_idle()
    other_scan_id = other_scan.json()["scan_id"]

    other_items = (await client.get(f"/scans/{other_scan_id}/items")).json()["items"]
    target_id = other_items[0]["item_id"]

    response = await client.patch(
        f"/scans/{scan_id}/items",
        json={"is_selected": True, "item_ids": [target_id]},
    )

    assert response.json()["changed"] == 0


async def test_changing_the_selection_moves_updated_at(
    client: AsyncClient, pool: asyncpg.Pool, scan_id: int
):
    """컬럼만 있고 갱신하지 않으면 그 값이 삽입 시각에 멈춰 거짓말을 한다.

    is_selected 를 바꾼 시각은 다른 어디에서도 유도할 수 없다.
    """
    items = (await client.get(f"/scans/{scan_id}/items")).json()["items"]
    target_id = items[0]["item_id"]

    before = await pool.fetchrow(
        "SELECT created_at, updated_at FROM ardp.con_scan_items WHERE item_id = $1", target_id
    )
    assert before["created_at"] is not None
    assert before["updated_at"] == before["created_at"]

    await client.patch(
        f"/scans/{scan_id}/items", json={"is_selected": False, "item_ids": [target_id]}
    )

    after = await pool.fetchrow(
        "SELECT created_at, updated_at FROM ardp.con_scan_items WHERE item_id = $1", target_id
    )
    assert after["updated_at"] > before["updated_at"]
    #: 만든 시각은 움직이지 않는다.
    assert after["created_at"] == before["created_at"]


async def test_an_untouched_item_keeps_its_updated_at(
    client: AsyncClient, pool: asyncpg.Pool, scan_id: int
):
    """지정한 것만 바꾼다. 이웃 항목의 시각까지 밀면 누가 무엇을 바꿨는지 알 수 없다."""
    items = (await client.get(f"/scans/{scan_id}/items")).json()["items"]
    target_id, neighbour_id = items[0]["item_id"], items[1]["item_id"]

    before = await pool.fetchval(
        "SELECT updated_at FROM ardp.con_scan_items WHERE item_id = $1", neighbour_id
    )

    await client.patch(
        f"/scans/{scan_id}/items", json={"is_selected": False, "item_ids": [target_id]}
    )

    after = await pool.fetchval(
        "SELECT updated_at FROM ardp.con_scan_items WHERE item_id = $1", neighbour_id
    )
    assert after == before
