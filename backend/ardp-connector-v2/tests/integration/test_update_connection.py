"""PATCH · DELETE /connections/{id} (spec 10장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def make(client: TestClient, name: str = "고객상담 NAS") -> dict:
    response = client.post(
        "/connections",
        json={
            "name": name,
            "connection_type": "ftp",
            "config": {
                "host": "ftp.company.internal",
                "port": 21,
                "base_path": "/incoming/data",
                "username": "data_user",
            },
            "secret": "hunter2",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def stored_secret(pool: asyncpg.Pool, connection_id: int) -> str | None:
    row = await pool.fetchrow(
        "SELECT secret FROM ardp.connections WHERE connection_id = $1::bigint",
        connection_id,
    )
    secret: str | None = row["secret"]
    return secret


def test_renaming_keeps_everything_else(client: TestClient):
    created = make(client)

    updated = client.patch(f"/connections/{created['connection_id']}", json={"name": "새 이름"})

    assert updated.status_code == 200
    assert updated.json()["name"] == "새 이름"
    assert updated.json()["config"] == created["config"]


@pytest.mark.asyncio
async def test_updating_without_a_secret_keeps_the_old_one(client: TestClient, pool: asyncpg.Pool):
    """**이름만 고치려다 자격증명이 날아가면 안 된다** (spec 8장)."""
    created = make(client)

    client.patch(f"/connections/{created['connection_id']}", json={"name": "새 이름"})

    assert await stored_secret(pool, created["connection_id"]) == "hunter2"


@pytest.mark.asyncio
async def test_sending_a_new_secret_replaces_it(client: TestClient, pool: asyncpg.Pool):
    created = make(client)

    client.patch(f"/connections/{created['connection_id']}", json={"secret": "새비밀번호"})

    assert await stored_secret(pool, created["connection_id"]) == "새비밀번호"


@pytest.mark.asyncio
async def test_sending_null_clears_the_secret(client: TestClient, pool: asyncpg.Pool):
    """**`null` 은 값을 보내지 않은 것과 다르다.** 사용자가 명시적으로 지우는 것이다.

    이 테스트가 지키는 것은 동작이 아니라 설계다. 누가 나중에 UPDATE 두 벌을
    `COALESCE` 하나로 단순화하면 값을 보내지 않은 것과 null 이 같아지고, 그 회귀를
    잡는 것은 이 테스트뿐이다. 나머지 아홉 개는 전부 통과한다.
    """
    created = make(client)

    client.patch(f"/connections/{created['connection_id']}", json={"secret": None})

    assert await stored_secret(pool, created["connection_id"]) is None


def test_updating_validates_the_config_against_the_driver(client: TestClient):
    created = make(client)

    response = client.patch(
        f"/connections/{created['connection_id']}", json={"config": {"port": 21}}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"


def test_renaming_to_a_taken_name_is_a_409(client: TestClient):
    make(client, "가")
    second = make(client, "나")

    response = client.patch(f"/connections/{second['connection_id']}", json={"name": "가"})

    assert response.status_code == 409
    assert response.json()["code"] == "duplicate_name"


def test_updating_a_missing_connection_is_a_404(client: TestClient):
    response = client.patch("/connections/999999999", json={"name": "x"})

    assert response.status_code == 404


def test_deleting_returns_204_and_the_row_is_gone(client: TestClient):
    created = make(client)

    assert client.delete(f"/connections/{created['connection_id']}").status_code == 204
    assert client.get(f"/connections/{created['connection_id']}").status_code == 404


def test_the_name_is_free_again_after_deleting(client: TestClient):
    """**soft delete 를 쓰지 않는 이유가 이것이다.**

    지웠는데 같은 이름으로 다시 만들 수 없으면 안 된다.
    """
    created = make(client, "고객상담 NAS")
    client.delete(f"/connections/{created['connection_id']}")

    again = client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "config": {
                "host": "h",
                "port": 21,
                "base_path": "/p",
                "username": "u",
            },
        },
    )

    assert again.status_code == 201


def test_deleting_a_missing_connection_is_a_404(client: TestClient):
    assert client.delete("/connections/999999999").status_code == 404


def test_sending_an_explicit_null_is_rejected_not_ignored(client: TestClient):
    """**조용한 무동작을 만들지 않습니다.**

    모든 필드가 선택이라 값을 보내지 않겠다는 표현이 이미 있습니다. 필드를 빼면 됩니다.
    그래서 `null` 을 보낸 것은 보내지 않은 것과 같은 뜻일 수 없고, 실제로는
    값을 비우고 싶다는 뜻으로 보내집니다.

    전에는 그것을 안 보낸 것과 똑같이 취급해 아무 일도 안 하고 200 을 냈습니다.
    호출자는 비웠다고 믿고, 값은 그대로 남습니다. **오류도 변화도 없는 응답이
    가장 나쁩니다.** 잘못됐다는 사실을 알 방법이 없기 때문입니다.

    비우려면 빈 문자열을 보냅니다. 그 길은 그대로 살아 있습니다.
    """
    created = make(client)

    response = client.patch(f"/connections/{created['connection_id']}", json={"description": None})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_a_null_name_or_config_is_rejected_too(client: TestClient):
    """`description` 만 막고 나머지를 두면, 같은 실수가 다른 필드에서 조용히 삽니다."""
    created = make(client)

    for field in ("name", "config"):
        response = client.patch(f"/connections/{created['connection_id']}", json={field: None})

        assert response.status_code == 422, f"{field}: {response.text}"


def test_null_is_still_how_you_clear_the_secret(client: TestClient):
    """**`secret` 만 예외입니다.** 거기서는 `null` 에 뜻이 있고, 지우는 유일한 길입니다.

    빈 문자열은 비밀번호가 빈 문자열이라는 뜻이지 비밀번호가 없다는 뜻이 아닙니다.
    앞 검사가 넓어져서 이것까지 막으면 자격증명을 지울 방법이 사라집니다.
    """
    created = make(client)

    response = client.patch(f"/connections/{created['connection_id']}", json={"secret": None})

    assert response.status_code == 200


def test_clearing_a_field_with_an_empty_string_still_works(client: TestClient):
    """`null` 을 막는다고 값을 비우는 것까지 막히면 안 됩니다."""
    created = make(client)

    response = client.patch(f"/connections/{created['connection_id']}", json={"description": ""})

    assert response.status_code == 200
    assert response.json()["description"] == ""
