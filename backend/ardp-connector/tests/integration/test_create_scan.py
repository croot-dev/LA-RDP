"""POST /scans 는 요청을 접수하고 즉시 응답한다 (spec 11장)."""

from __future__ import annotations

import json
from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import Settings
from tests.integration.conftest import FtpFixture


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


@pytest.fixture()
def connection_id(client: TestClient, ftp_server: FtpFixture) -> int:
    created = client.post(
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
    assert created.status_code == 201, created.text
    return created.json()["connection_id"]


def test_starting_a_scan_returns_202_immediately(client: TestClient, connection_id: int):
    """동기로 처리하면 파일이 많은 원천에서 프록시 타임아웃으로 끊기고,
    화면은 스캔이 실패한 것으로 읽는다. 실제로는 실행 중인데도 그렇다.
    """
    response = client.post("/scans", json={"connection_id": connection_id, "source_path": "/"})

    assert response.status_code == 202
    assert response.json()["status"] in {"queued", "running", "done"}
    assert response.json()["scan_id"]


def test_omitting_the_path_uses_the_connection_default(client: TestClient, connection_id: int):
    """커넥션의 기본 경로는 스캔이 경로를 지정하지 않을 때 쓰는 값이다 (spec 2장)."""
    response = client.post("/scans", json={"connection_id": connection_id})

    assert response.status_code == 202
    assert response.json()["source_path"] == "/"


def test_scan_source_path_is_composed_under_the_connection_base_path(
    client: TestClient, ftp_server: FtpFixture
):
    """받은 source_path 는 base_path 를 대체하지 않고 그 아래로 합성되어 저장된다."""
    # 등록이 base_path 로 들어가 보므로 그 디렉터리가 실재해야 한다.
    (ftp_server.root / "download").mkdir(exist_ok=True)
    connection = client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "direction_type": "source",
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": "/download",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    ).json()

    response = client.post(
        "/scans", json={"connection_id": connection["connection_id"], "source_path": "/upload"}
    )

    assert response.status_code == 202
    assert response.json()["source_path"] == "/download/upload"


def test_scanning_an_unknown_connection_is_a_404(client: TestClient):
    response = client.post("/scans", json={"connection_id": 999999999})

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


#: 원천이 옮겨 가거나 포트가 막혀서 못 쓰게 된 커넥션이다. **API 로는 못 만든다** —
#: 등록도 수정도 실제로 붙어 보기 때문이다. 그래서 저장소를 지나 SQL 로 직접 넣는다.
_UNREACHABLE = {"host": "127.0.0.1", "port": 1, "base_path": "/", "username": "u"}


async def break_the_stored_source(pool: asyncpg.Pool, connection_id: int) -> None:
    await pool.execute(
        "UPDATE ardp.con_connections SET config = $2::jsonb WHERE connection_id = $1::bigint",
        connection_id,
        json.dumps(_UNREACHABLE),
    )


async def test_a_connection_in_error_is_still_scannable(
    client: TestClient, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """**상태는 경고이지 차단이 아니다.**

    목업이 연결 상태에 오류가 있는데 계속 선택할지 묻고, 선택할 수 있도록
    열어 두었다.
    """
    # 등록은 붙어 봐야 통과하므로, 붙는 값으로 만든 뒤에 고장 낸다.
    broken = client.post(
        "/connections",
        json={
            "name": "백업 NAS",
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
    ).json()
    await break_the_stored_source(pool, broken["connection_id"])
    client.post(f"/connections/{broken['connection_id']}/test")
    assert client.get(f"/connections/{broken['connection_id']}").json()["status"] == "error"

    response = client.post("/scans", json={"connection_id": broken["connection_id"]})

    assert response.status_code == 202


def test_getting_a_scan_shows_the_progress_fields_the_screen_polls(
    client: TestClient, connection_id: int
):
    started = client.post("/scans", json={"connection_id": connection_id}).json()

    found = client.get(f"/scans/{started['scan_id']}")

    assert found.status_code == 200
    body = found.json()
    assert body["scan_id"] == started["scan_id"]
    assert body["item_count"] >= 0
    assert body["total_bytes"] >= 0
    assert "error" in body


def test_a_missing_scan_is_a_404(client: TestClient):
    assert client.get("/scans/999999999").status_code == 404


def test_deleting_a_connection_takes_its_scans(
    client: TestClient, connection_id: int, pool: asyncpg.Pool
):
    """FK 가 없으므로 애플리케이션이 자식부터 지운다. 그러지 않으면 어느 원천의
    것인지 알 수 없는 목록이 쌓인다.
    """
    started = client.post("/scans", json={"connection_id": connection_id}).json()

    client.delete(f"/connections/{connection_id}")

    assert client.get(f"/scans/{started['scan_id']}").status_code == 404
