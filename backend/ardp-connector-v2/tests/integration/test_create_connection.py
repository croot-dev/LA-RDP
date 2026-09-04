"""POST /connections 로 커넥션을 등록한다 (spec 10장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 은 스키마를 미리 만들어 둔다. 앱은 자기 풀을 새로 연다.

    `TestClient` 는 별도 스레드·이벤트루프에서 앱을 돈다. `pool` 픽스처의
    커넥션을 그대로 건네면 asyncpg 커넥션이 다른 루프에서 쓰인 것으로 보여
    죽는다(loop-bound). 같은 DB 를 가리키므로 스키마·데이터는 공유된다.
    """
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def body(**over) -> dict:
    payload = {
        "name": "고객상담 NAS",
        "connection_type": "ftp",
        "config": {
            "host": "ftp.company.internal",
            "port": 21,
            "base_path": "/incoming/data",
            "username": "data_user",
        },
        "secret": "hunter2",
    }
    payload.update(over)
    return payload


def test_creating_returns_201_with_location(client: TestClient):
    response = client.post("/connections", json=body())

    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "고객상담 NAS"
    assert created["connection_type"] == "ftp"
    assert created["status"] == "unverified"
    assert response.headers["location"] == f"/connections/{created['connection_id']}"


def test_the_secret_never_comes_back(client: TestClient):
    """마스킹하는 것이 아니라 아예 없다. 응답 어디에도 그 필드가 없다."""
    response = client.post("/connections", json=body())

    assert "hunter2" not in response.text
    assert "secret" not in response.json()


@pytest.mark.asyncio
async def test_the_secret_is_stored_in_plain_text(client: TestClient, pool: asyncpg.Pool):
    """**MVP 범위에서는 평문으로 저장한다** (spec §18, 사용자 결정).

    응답에 실리지 않는 것과 DB 에 저장되는 것은 다른 질문이다. 이 테스트는
    후자를 본다. 컬럼 이름이 `secret` 인 이유도 같다. 암호화하지 않으면서
    `encrypted_secret` 이라는 이름을 쓰면 그 이름이 거짓말이 된다.
    """
    created = client.post("/connections", json=body()).json()

    stored = await pool.fetchval(
        "SELECT secret FROM ardp.connections WHERE connection_id = $1::bigint",
        created["connection_id"],
    )

    assert stored == "hunter2"


def test_a_duplicate_name_is_a_409(client: TestClient):
    """DB 유니크 위반을 잡는다. 미리 SELECT 하면 경쟁 상태가 남는다."""
    client.post("/connections", json=body())

    again = client.post("/connections", json=body())

    assert again.status_code == 409
    assert again.headers["content-type"].startswith("application/problem+json")
    assert again.json()["code"] == "duplicate_name"


def test_an_unknown_type_is_a_422(client: TestClient):
    response = client.post("/connections", json=body(connection_type="carrier-pigeon"))

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_type"


def test_a_broken_config_names_the_field(client: TestClient):
    """어느 필드가 잘못됐는지 함께 알려 준다. 잘못됐다는 말만으로는 고칠 수 없다."""
    response = client.post("/connections", json=body(config={"port": 21}))

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"
    assert "host" in response.json()["detail"]


@pytest.mark.asyncio
async def test_a_failed_registration_leaves_nothing_behind(client: TestClient, pool: asyncpg.Pool):
    """거절된 등록은 **저장되지 않는다.** 남으면 화면에는 등록된 것으로 보인다.

    목록 경로가 아니라 **DB 를 직접 센다.** 이 테스트가 확인하려는 것은
    저장되지 않았다는 사실이지 목록이 비어 있다는 사실이 아니다.
    """
    client.post("/connections", json=body(connection_type="carrier-pigeon"))

    stored = await pool.fetchval("SELECT count(*) FROM ardp.connections")

    assert stored == 0
