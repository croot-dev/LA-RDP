"""POST /connections 로 커넥션을 등록한다 (spec 10장)."""

from __future__ import annotations

from collections.abc import Callable, Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import Settings

from .conftest import FtpFixture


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


@pytest.fixture()
def body(ftp_server: FtpFixture) -> Callable[..., dict]:
    """등록 요청 한 벌. **주소는 실재하는 서버를 가리킨다.**

    등록이 그 방향으로 쓸 수 있는지 실제로 확인하므로, 가짜 주소를 쓰면 이 파일의
    모든 테스트가 접속 실패로 끝난다.
    """
    (ftp_server.root / "incoming").mkdir(exist_ok=True)

    def make(**over) -> dict:
        payload = {
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "direction_type": "source",
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": "/incoming",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        }
        payload.update(over)
        return payload

    return make


def test_creating_returns_201_with_location(client: TestClient, body: Callable[..., dict]):
    response = client.post("/connections", json=body())

    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "고객상담 NAS"
    assert created["connection_type"] == "ftp"
    assert created["status"] == "unverified"
    assert response.headers["location"] == f"/connections/{created['connection_id']}"


def test_the_secret_never_comes_back(client: TestClient, body: Callable[..., dict]):
    """마스킹하는 것이 아니라 아예 없다. 응답 어디에도 그 필드가 없다."""
    response = client.post("/connections", json=body())

    assert "hunter2" not in response.text
    assert "secret" not in response.json()


@pytest.mark.asyncio
async def test_the_secret_is_stored_in_plain_text(
    client: TestClient, pool: asyncpg.Pool, body: Callable[..., dict]
):
    """**MVP 범위에서는 평문으로 저장한다** (spec §18, 사용자 결정).

    응답에 실리지 않는 것과 DB 에 저장되는 것은 다른 질문이다. 이 테스트는
    후자를 본다. 컬럼 이름이 `secret` 인 이유도 같다. 암호화하지 않으면서
    `encrypted_secret` 이라는 이름을 쓰면 그 이름이 거짓말이 된다.
    """
    created = client.post("/connections", json=body()).json()

    stored = await pool.fetchval(
        "SELECT secret FROM ardp.con_connections WHERE connection_id = $1::bigint",
        created["connection_id"],
    )

    assert stored == "hunter2"


def test_a_duplicate_name_is_a_409(client: TestClient, body: Callable[..., dict]):
    """DB 유니크 위반을 잡는다. 미리 SELECT 하면 경쟁 상태가 남는다."""
    client.post("/connections", json=body())

    again = client.post("/connections", json=body())

    assert again.status_code == 409
    assert again.headers["content-type"].startswith("application/problem+json")
    assert again.json()["code"] == "duplicate_name"


def test_an_unknown_type_is_a_422(client: TestClient, body: Callable[..., dict]):
    response = client.post("/connections", json=body(connection_type="carrier-pigeon"))

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_type"


def test_a_broken_config_names_the_field(client: TestClient, body: Callable[..., dict]):
    """어느 필드가 잘못됐는지 함께 알려 준다. 잘못됐다는 말만으로는 고칠 수 없다."""
    response = client.post("/connections", json=body(config={"port": 21}))

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"
    assert "host" in response.json()["detail"]


@pytest.mark.asyncio
async def test_a_failed_registration_leaves_nothing_behind(
    client: TestClient, pool: asyncpg.Pool, body: Callable[..., dict]
):
    """거절된 등록은 **저장되지 않는다.** 남으면 화면에는 등록된 것으로 보인다.

    목록 경로가 아니라 **DB 를 직접 센다.** 이 테스트가 확인하려는 것은
    저장되지 않았다는 사실이지 목록이 비어 있다는 사실이 아니다.
    """
    client.post("/connections", json=body(connection_type="carrier-pigeon"))

    stored = await pool.fetchval("SELECT count(*) FROM ardp.con_connections")

    assert stored == 0


@pytest.mark.asyncio
async def test_direction_type_is_stored(
    client: TestClient, pool: asyncpg.Pool, body: Callable[..., dict]
):
    created = client.post("/connections", json=body()).json()

    stored = await pool.fetchval(
        "SELECT direction_type FROM ardp.con_connections WHERE connection_id = $1::bigint",
        created["connection_id"],
    )

    assert stored == "source"


def test_direction_type_is_required(client: TestClient, body: Callable[..., dict]):
    """방향을 안 적으면 등록이 거절된다. 기본값을 채워 주면 목적지로 쓸 커넥션이
    조용히 원천으로 등록되고, 그 사실은 수집이 돌 때에야 드러난다.
    """
    payload = body()
    del payload["direction_type"]

    response = client.post("/connections", json=payload)

    assert response.status_code == 422


def test_direction_type_comes_back_in_the_response(client: TestClient, body: Callable[..., dict]):
    created = client.post("/connections", json=body()).json()

    assert created["direction_type"] == "source"


def test_postgres_cannot_be_a_destination(client: TestClient, body: Callable[..., dict]):
    """**적재 목적지는 파일을 받는 유형만 될 수 있다.** 팩은 파일이고 PostgreSQL 은
    그것을 받을 자리가 아니다. 등록을 막지 않으면 이 사실이 수집이 아니라 적재가
    돌 때 드러난다.
    """
    response = client.post(
        "/connections",
        json=body(
            connection_type="postgres",
            direction_type="destination",
            config={
                "host": "db.company.internal",
                "database": "customer_db",
                "schema_name": "public",
                "username": "readonly_user",
            },
        ),
    )

    assert response.status_code == 400
    assert response.json()["code"] == "unsupported_direction"


_UNREACHABLE = {
    "host": "no-such-host.invalid",
    "port": 21,
    "base_path": "/",
    "username": "u",
}


def test_an_unreachable_source_is_rejected_at_creation(
    client: TestClient, body: Callable[..., dict]
):
    """**붙어 보지 않고 등록하면 수집이 돌 때에야 틀렸다는 것을 안다.**"""
    response = client.post("/connections", json=body(config=_UNREACHABLE))

    assert response.status_code == 422
    assert response.json()["code"] == "direction_unverified"


@pytest.mark.asyncio
async def test_a_rejected_registration_leaves_nothing_behind(
    client: TestClient, pool: asyncpg.Pool, body: Callable[..., dict]
):
    client.post("/connections", json=body(config=_UNREACHABLE))

    stored = await pool.fetchval("SELECT count(*) FROM ardp.con_connections")

    assert stored == 0
