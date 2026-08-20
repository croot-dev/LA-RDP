"""컴포넌트 API — **HTTP 가 서비스 호출로 옮겨지기만 하는가.**

여기서 검사하는 것은 라우팅과 «오류가 계약이 되는가» 다. 규칙 자체는
`test_data_connector_service` 가 본다. 규칙을 두 곳에서 검사하면 규칙을 고칠 때
두 곳이 갈린다.

`ardp-app-api` 는 이 상태 코드를 그대로 전달한다. 여기서 500 으로 새면 화면은
「고객 입력이 틀렸다」와 「우리가 깨졌다」를 구분하지 못한다.
"""

from __future__ import annotations

import pytest
from ardp.connector.adapters.filesystem import FilesystemScanner
from ardp.connector.api import PREFIX, create_app
from ardp.connector.service import DataConnectorService
from ardp.connector.settings import ConnectorSettings
from fastapi.testclient import TestClient

from tests.support.spec_store import InMemorySpecStore


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "a.pdf").write_bytes(b"a" * 10)
    (tmp_path / "deep").mkdir()
    (tmp_path / "deep" / "b.txt").write_bytes(b"b" * 20)
    return tmp_path


@pytest.fixture
def client(tree):
    scanner = FilesystemScanner(ConnectorSettings(connector_allowed_roots=str(tree)))
    service = DataConnectorService(InMemorySpecStore(), scanner)
    return TestClient(create_app(service), raise_server_exceptions=False)


@pytest.fixture
def spec_id(client, tree) -> str:
    """등록 → 정의 → 스캔. 화면의 1단계가 여기까지다."""
    connection = client.post(
        f"{PREFIX}/connections", json={"name": "고객상담 NAS", "root_path": str(tree)}
    ).json()
    spec = client.post(
        f"{PREFIX}/specs", json={"name": "고객 상담 데이터 분석", "connection_id": connection["id"]}
    ).json()
    scan = client.post(f"{PREFIX}/scan", json={"spec_id": spec["id"]}).json()
    assert client.get(f"{PREFIX}/scan/{scan['id']}").json()["state"] == "done"
    return spec["id"]


# ── 연결 ─────────────────────────────────────────────────────────────
def test_registering_and_listing_connections(client, tree) -> None:
    created = client.post(
        f"{PREFIX}/connections", json={"name": "고객상담 NAS", "root_path": str(tree)}
    )
    assert created.status_code == 201
    assert created.json()["state"] == "ok"

    listed = client.get(f"{PREFIX}/connections")
    assert listed.status_code == 200
    assert [c["name"] for c in listed.json()] == ["고객상담 NAS"]


def test_a_source_outside_the_whitelist_is_a_400_not_a_500(client, tree) -> None:
    """**고객 입력이 틀린 것과 우리가 깨진 것은 다른 코드다.**"""
    response = client.post(
        f"{PREFIX}/connections", json={"name": "허용 밖", "root_path": str(tree.parent)}
    )
    assert response.status_code == 400
    assert response.json()["detail"]


def test_testing_a_missing_connection_is_a_404(client) -> None:
    assert client.post(f"{PREFIX}/connections/없음/test").status_code == 404


# ── 스캔 ─────────────────────────────────────────────────────────────
def test_scan_is_accepted_and_then_reports_done(client, spec_id) -> None:
    """202 로 접수하고, 화면은 상태를 폴링한다.

    동기로 처리하면 파일이 많은 원천에서 요청이 끊기고, 화면은 스캔이 «실패»한
    것으로 읽는다 — 실제로는 돌고 있는데.
    """
    page = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id}).json()
    assert page["total"] == 2
    assert {f["path"] for f in page["files"]} == {"a.pdf", "deep/b.txt"}


def test_scan_returns_202(client, tree) -> None:
    connection = client.post(
        f"{PREFIX}/connections", json={"name": "n", "root_path": str(tree)}
    ).json()
    spec = client.post(
        f"{PREFIX}/specs", json={"name": "j", "connection_id": connection["id"]}
    ).json()
    assert client.post(f"{PREFIX}/scan", json={"spec_id": spec["id"]}).status_code == 202


# ── 목록 ─────────────────────────────────────────────────────────────
def test_the_file_page_carries_the_total(client, spec_id) -> None:
    """화면이 «총 237개 · 12페이지»를 그리려면 페이지와 총계가 같이 와야 한다."""
    page = client.post(
        f"{PREFIX}/spec-files", json={"spec_id": spec_id, "offset": 0, "limit": 1}
    ).json()
    assert len(page["files"]) == 1 and page["total"] == 2


def test_search_narrows_the_page(client, spec_id) -> None:
    page = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id, "query": "pdf"}).json()
    assert page["total"] == 1 and page["files"][0]["path"] == "a.pdf"


def test_limit_is_bounded(client, spec_id) -> None:
    """상한이 없으면 «전부 주세요» 한 번이 컴포넌트의 메모리를 목록 크기로 만든다."""
    response = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id, "limit": 100000})
    assert response.status_code == 422


# ── 선택과 확정 ──────────────────────────────────────────────────────
def test_select_then_apply(client, spec_id) -> None:
    files = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id}).json()["files"]
    ids = [f["id"] for f in files]

    selected = client.post(
        f"{PREFIX}/spec-files/select", json={"spec_id": spec_id, "file_ids": ids, "value": True}
    )
    assert selected.json() == {"changed": 2}

    applied = client.post(f"{PREFIX}/apply", json={"spec_id": spec_id})
    assert applied.status_code == 200 and applied.json()["state"] == "applied"


def test_applying_nothing_is_a_400(client, spec_id) -> None:
    response = client.post(f"{PREFIX}/apply", json={"spec_id": spec_id})
    assert response.status_code == 400


def test_excluding_takes_a_file_out_of_the_targets(client, spec_id) -> None:
    files = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id}).json()["files"]
    ids = [f["id"] for f in files]
    client.post(
        f"{PREFIX}/spec-files/select", json={"spec_id": spec_id, "file_ids": ids, "value": True}
    )
    client.post(
        f"{PREFIX}/spec-files/exclude",
        json={"spec_id": spec_id, "file_ids": ids[:1], "value": True},
    )

    page = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id}).json()
    excluded = next(f for f in page["files"] if f["id"] == ids[0])
    assert excluded["selected"] and excluded["excluded"]


# ── 수집 ─────────────────────────────────────────────────────────────
def test_collect_without_a_destination_is_a_400(client, spec_id) -> None:
    """목적지가 없으면 «수집됐다»가 아니라 «수집할 수 없다»여야 한다."""
    files = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id}).json()["files"]
    client.post(
        f"{PREFIX}/spec-files/select",
        json={"spec_id": spec_id, "file_ids": [files[0]["id"]], "value": True},
    )
    client.post(f"{PREFIX}/apply", json={"spec_id": spec_id})

    response = client.post(
        f"{PREFIX}/collect", json={"spec_id": spec_id, "file_id": files[0]["id"]}
    )
    assert response.status_code == 400


def test_collect_before_apply_is_refused(client, spec_id) -> None:
    """확정 전에 수집이 시작되면 «고르는 중»인 목록이 대상이 된다."""
    files = client.post(f"{PREFIX}/spec-files", json={"spec_id": spec_id}).json()["files"]
    response = client.post(
        f"{PREFIX}/collect", json={"spec_id": spec_id, "file_id": files[0]["id"]}
    )
    assert response.status_code == 400


# ── 계약 표면 ────────────────────────────────────────────────────────
def test_every_declared_route_exists(client) -> None:
    """**인터페이스 정의서(DC-API-001~008)의 URI 를 그대로 연다.**

    중간에서 이름을 바꾸면 그 표는 두 번 읽어야 하는 문서가 된다.
    """
    paths = {route.path for route in client.app.routes}
    for declared in (
        f"{PREFIX}/collect",
        f"{PREFIX}/connections",
        f"{PREFIX}/specs",
        f"{PREFIX}/scan",
        f"{PREFIX}/apply",
        f"{PREFIX}/spec-files",
        f"{PREFIX}/spec-files/exclude",
    ):
        assert declared in paths, f"정의서의 URI 가 열려 있지 않다: {declared}"


def test_health_says_which_component_it_is(client) -> None:
    body = client.get("/health").json()
    assert body["component"] == "data-connector"
