"""화면은 폼과 목록 표를 서버가 선언한 값으로 그린다 (spec 9장 a).

유형이 9종이면 폼 9벌 + 표 9벌을 프론트에 손으로 박는 것이 곧 두 벌 관리이고,
필드 하나가 늘 때마다 양쪽을 고쳐야 하고, 결국 한쪽만 고쳐지는 사고가 난다.
"""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import Settings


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


def test_the_list_is_not_empty(client: TestClient):
    """빈 집합 위에서 통과하는 검사를 만들지 않는다."""
    types = client.get("/connection-types").json()["types"]

    assert len(types) >= 1


def test_every_type_carries_both_a_form_schema_and_list_columns(client: TestClient):
    for entry in client.get("/connection-types").json()["types"]:
        assert entry["config_schema"]["properties"], entry["connection_type"]
        assert entry["list_columns"], entry["connection_type"]


def test_the_ftp_form_schema_matches_the_mockup(client: TestClient):
    """목업의 FTP 폼이다. Host · Port · 기본 경로 · 사용자 ID · Passive Mode 로 구성된다."""
    response = client.get("/connection-types").json()
    types = {entry["connection_type"]: entry for entry in response["types"]}

    properties = types["ftp"]["config_schema"]["properties"]
    assert set(properties) == {"host", "port", "base_path", "username", "is_passive"}
    assert properties["port"]["default"] == 21
    assert properties["is_passive"]["default"] is True


def test_the_form_schema_never_contains_the_secret(client: TestClient):
    """비밀번호는 config 밖에 있고, 폼 스키마에도 없다."""
    for entry in client.get("/connection-types").json()["types"]:
        assert "secret" not in entry["config_schema"]["properties"]
        assert "password" not in entry["config_schema"]["properties"]


def test_a_column_type_is_one_the_screen_knows_how_to_format(client: TestClient):
    """화면이 type 을 보고 표시 형식을 정한다. 모르는 값이 오면 그리지 못한다."""
    known = {"text", "bytes", "datetime", "number"}

    for entry in client.get("/connection-types").json()["types"]:
        for column in entry["list_columns"]:
            assert column["type"] in known, f"{entry['connection_type']}: {column}"


def test_the_jira_form_schema_carries_every_field_the_driver_declares(client: TestClient):
    """등록 폼이 이 선언으로 그려진다. 필드가 빠지면 화면에 칸이 없다."""
    entries = client.get("/connection-types").json()["types"]
    types = {entry["connection_type"]: entry for entry in entries}

    properties = types["jira"]["config_schema"]["properties"]
    assert set(properties) == {
        "host",
        "port",
        "context_path",
        "username",
        "is_ssl",
        "verify_ssl",
        "project",
        "statuses",
    }
    assert properties["port"]["default"] == 443
    assert properties["verify_ssl"]["default"] is True
    assert "project" in types["jira"]["config_schema"]["required"]
