"""GET /connections 의 오프셋 페이지네이션과 검색, 필터를 확인한다 (spec 10장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import Settings

from .conftest import FtpFixture


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def make(
    client: TestClient,
    ftp_server: FtpFixture,
    name: str,
    sub: str = "incoming",
    direction_type: str = "source",
) -> dict:
    """등록이 실제로 붙어 보므로 주소는 실재하는 서버를 가리킨다.

    커넥션마다 다른 접속 정보가 필요한 자리는 호스트가 아니라 `sub`(base_path)
    로 가른다. 호스트를 가르려면 서버를 여러 개 띄워야 하고, 이 파일이 확인하는
    것은 목록과 검색이지 접속이 아니다.
    """
    (ftp_server.root / sub).mkdir(exist_ok=True)
    response = client.post(
        "/connections",
        json={
            "name": name,
            "connection_type": "ftp",
            "direction_type": direction_type,
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": f"/{sub}",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_an_empty_list_is_200_not_404(client: TestClient):
    """**빈 목록과 대상이 없는 것은 다른 사건이다.** 화면이 둘을 다르게 보여준다."""
    response = client.get("/connections")

    assert response.status_code == 200
    assert response.json() == {"items": [], "page": 1, "size": 10, "total": 0, "total_pages": 1}


def test_the_envelope_carries_the_page_numbers_the_screen_draws(
    client: TestClient, ftp_server: FtpFixture
):
    """화면의 페이지 번호 목록과 전체 개수 표시가 이 값들이다."""
    for index in range(12):
        make(client, ftp_server, f"NAS {index:02d}")

    response = client.get("/connections", params={"page": 2, "size": 10})
    body = response.json()

    assert body["total"] == 12
    assert body["total_pages"] == 2
    assert body["page"] == 2
    assert len(body["items"]) == 2


def test_the_list_carries_the_two_summary_lines(client: TestClient, ftp_server: FtpFixture):
    """CONNECTION INFO 는 서버가 만든다. 유형을 아는 곳이 서버뿐이기 때문이다."""
    make(client, ftp_server, "상품정보 FTP", sub="product")

    item = client.get("/connections").json()["items"][0]

    assert item["info_primary"] == f"{ftp_server.host}:{ftp_server.port}"
    assert item["info_secondary"] == "Path: /product"


def test_search_looks_at_the_name(client: TestClient, ftp_server: FtpFixture):
    make(client, ftp_server, "고객상담 NAS")
    make(client, ftp_server, "백업 NAS")

    body = client.get("/connections", params={"q": "고객상담"}).json()

    assert [item["name"] for item in body["items"]] == ["고객상담 NAS"]


def test_search_also_looks_at_the_connection_info(client: TestClient, ftp_server: FtpFixture):
    """목업에 Connection 이름 또는 접속 정보 검색이라고 적혀 있다."""
    make(client, ftp_server, "가", sub="product")
    make(client, ftp_server, "나", sub="backup")

    body = client.get("/connections", params={"q": "product"}).json()

    assert [item["name"] for item in body["items"]] == ["가"]


def test_search_never_touches_the_secret(client: TestClient, ftp_server: FtpFixture):
    """자격증명이 config 밖에 있으므로 검색이 비밀번호를 훑지 않는다 (spec 8장)."""
    make(client, ftp_server, "가")

    body = client.get("/connections", params={"q": "hunter2"}).json()

    assert body["items"] == []


def test_filtering_by_status_uses_the_stored_column(client: TestClient, ftp_server: FtpFixture):
    make(client, ftp_server, "가")

    assert client.get("/connections", params={"status": "unverified"}).json()["total"] == 1
    assert client.get("/connections", params={"status": "ok"}).json()["total"] == 0


def test_a_wildcard_in_the_search_is_a_literal(client: TestClient, ftp_server: FtpFixture):
    """`%` 와 `_` 는 사용자가 입력한 글자이지 ILIKE 의 문법이 아니다.

    막지 않으면 `%` 를 친 사람이 전부를 받는다. 파라미터 바인딩은 주입을
    막지 와일드카드를 막지 않는다. 그것은 값이 아니라 패턴의 문법이기 때문이다.
    """
    make(client, ftp_server, "100%")
    make(client, ftp_server, "가")
    make(client, ftp_server, "나")

    everything = client.get("/connections").json()["total"]
    assert everything > 1, "빈 집합 위에서 통과하지 않게"

    body = client.get("/connections", params={"q": "%"}).json()

    assert body["total"] < everything, "% 가 와일드카드로 살아 전부를 받았다"
    assert [item["name"] for item in body["items"]] == ["100%"]


def test_size_over_the_cap_is_a_422(client: TestClient):
    """상한이 없으면 목록 하나가 메모리를 정한다.

    **응답 형식까지 확인한다.** 상태 코드만 보면 이 경로만 다른 오류 형식을 내도 알 수 없다.
    """
    response = client.get("/connections", params={"size": 100_000})

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "invalid_query"


def test_one_connection_has_the_same_shape_as_a_list_row(
    client: TestClient, ftp_server: FtpFixture
):
    """단건이 목록 한 줄과 다르면 화면이 타입을 두 벌 갖는다."""
    created = make(client, ftp_server, "고객상담 NAS")

    one = client.get(f"/connections/{created['connection_id']}")

    assert one.status_code == 200
    assert one.json() == client.get("/connections").json()["items"][0]


def test_a_missing_connection_is_a_404(client: TestClient):
    response = client.get("/connections/999999999")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_an_unknown_status_filter_is_a_422_not_an_empty_list(client: TestClient):
    """모르는 값에 빈 결과로 답하면 오타나 enum 변경이 데이터가 없는 것으로 보인다."""
    response = client.get("/connections", params={"status": "nonsense"})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_query"


def test_an_unknown_connection_type_filter_is_a_422_not_an_empty_list(client: TestClient):
    """등록할 때는 같은 값이 422 `unknown_type` 인데 필터에서 조용하면 안 된다."""
    response = client.get("/connections", params={"connection_type": "nope"})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_query"


@pytest.mark.asyncio
async def test_a_row_whose_config_no_longer_matches_the_driver_does_not_break_the_list(
    client: TestClient, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """**한 행이 목록 전체를 500 으로 만들면 안 된다.**

    `config` 는 jsonb 라 마이그레이션을 따라가지 않는다. 드라이버가 `FtpConfig`
    에서 필드를 지우거나 이름을 바꾸면, 이미 저장된 행의 `config` 는 그 순간
    모델과 어긋난다. API 로는 이런 행을 만들 수 없다. 등록이 `config` 를
    검증하기 때문이다. 그래서 저장소를 지나 SQL 로 직접 넣는다.
    """
    await pool.execute(
        """
        INSERT INTO ardp.con_connections (name, connection_type, config)
        VALUES ($1, 'ftp', $2::jsonb)
        """,
        "낡은 FTP",
        '{"host": "ftp.old.internal", "port": 21, "base_path": "/old", '
        '"username": "old_user", "removed_field": "값"}',
    )
    make(client, ftp_server, "정상 FTP")

    listed = client.get("/connections")

    assert listed.status_code == 200
    names = {item["name"] for item in listed.json()["items"]}
    assert names == {"낡은 FTP", "정상 FTP"}, "고장 난 행도 목록에 남아야 고칠 수 있다"

    broken = next(item for item in listed.json()["items"] if item["name"] == "낡은 FTP")
    assert broken["info_primary"]
    assert broken["info_secondary"]

    one = client.get(f"/connections/{broken['connection_id']}")
    assert one.status_code == 200
    assert one.json() == broken


def test_direction_type_narrows_the_list(client: TestClient, ftp_server: FtpFixture):
    """원천과 목적지는 화면에서 따로 고른다. 한 목록에 섞여 나오면 적재용 커넥션을
    수집 원천으로 고르는 일이 생긴다.
    """
    make(client, ftp_server, "수집 NAS")
    make(client, ftp_server, "적재 NAS", direction_type="destination")

    found = client.get("/connections", params={"direction_type": "destination"}).json()

    assert [item["name"] for item in found["items"]] == ["적재 NAS"]
