"""선택 목록은 유형 중립 라우트 하나다. 유형별 경로를 만들지 않는다."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import Settings


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def test_a_type_without_choices_answers_with_an_empty_list(client: TestClient):
    """FTP 는 목록으로 고를 값이 없다."""
    response = client.post(
        "/connections/options/ftp/base_path", json={"config": {}, "secret": None}
    )

    assert response.status_code == 200
    assert response.json() == {"options": []}


def test_an_unknown_type_is_refused(client: TestClient):
    response = client.post("/connections/options/carrier-pigeon/project", json={"config": {}})

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_type"


def test_an_unknown_field_name_is_refused(client: TestClient):
    response = client.post(
        "/connections/options/jira/database",
        json={"config": {"host": "jira.local", "username": "docbot"}},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_field_name"


def test_a_config_that_cannot_connect_is_refused(client: TestClient):
    response = client.post("/connections/options/jira/project", json={"config": {}})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"


def test_a_malformed_request_does_not_echo_the_secret_back(client: TestClient):
    """검증 실패 응답이 자격증명을 되돌려 보내면 안 된다.

    `problem.py` 는 pydantic 오류에서 `input` 을 벗겨낸다. 이 경로에서도 그
    처리가 실제로 지켜지는지 본다.
    """
    secret = "hunter2"  # noqa: S105 (유출 여부를 확인하려는 값이다)

    response = client.post(
        "/connections/options/jira/project",
        json={"config": "이러면 안 된다", "secret": secret},
    )

    assert response.status_code == 422
    assert secret not in response.text
    assert "input" not in response.json()["errors"][0]
