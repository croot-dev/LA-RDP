"""REST 표면 — **프론트가 보는 계약이 실제로 서는가.**

계약(openapi.json)은 코드에서 «생성»되지만, 생성된 계약이 실제로 응답과 맞는지는
별개의 질문이다. 여기서 그 둘을 같이 확인한다.
"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from ardp.app.api.main import API_PREFIX, create_app  # noqa: E402


@pytest.fixture(scope="module")
def client(ctx):
    return TestClient(create_app(ctx))


def test_root_sends_a_human_to_the_docs(client) -> None:
    """**API 서버의 첫인상이 맨 404 이면 안 된다.**

    포트가 틀렸나 · 서버가 죽었나 · 경로가 틀렸나 — 셋 다 똑같이 404 로 보인다.
    문서로 보내면 화면이 뜨는 것만으로 셋이 한 번에 답해진다.
    """
    landing = client.get("/", follow_redirects=False)
    assert landing.status_code in (307, 308)
    assert landing.headers["location"] == "/docs"
    assert client.get("/docs").status_code == 200
    assert client.get("/favicon.ico").status_code == 204


def test_operator_conveniences_stay_out_of_the_contract(client) -> None:
    """편의 라우트가 계약에 새면 편의를 하나 넣을 때마다 프론트가 재생성된다."""
    paths = client.get(f"{API_PREFIX}/openapi.json").json()["paths"]
    assert "/" not in paths and "/favicon.ico" not in paths
    assert all(p.startswith(API_PREFIX) for p in paths)


def test_health_reports_the_assembled_combination(client) -> None:
    body = client.get(f"{API_PREFIX}/health").json()
    assert body["status"] == "ok"
    assert body["engine_digest"], "엔진 지문이 비어 있다 — 재현성 기록의 뿌리다"
    assert len(body["components"]) >= 11


def test_product_endpoint_serves_screen_configuration_as_data(client) -> None:
    """메뉴 하나 바꾸려고 프론트를 다시 빌드해야 한다면 이 엔드포인트가 제 역할을 못 한다."""
    body = client.get(f"{API_PREFIX}/product").json()
    assert body["ui"]["config"]["navigation"]
    assert body["terms"]


def test_run_then_read_it_back(client) -> None:
    started = client.post(f"{API_PREFIX}/runs", json={"partition": "2026-08-01|handbook"})
    assert started.status_code == 202
    run_id = started.json()["run_id"]

    fetched = client.get(f"{API_PREFIX}/runs/{run_id}", params={"partition": "2026-08-01|handbook"})
    assert fetched.status_code == 200
    assert [s["step"] for s in fetched.json()["steps"]] == [
        s["step"] for s in started.json()["steps"]
    ]


def test_lineage_endpoint_answers_the_product_claim(client) -> None:
    started = client.post(f"{API_PREFIX}/runs", json={"partition": "2026-08-01|handbook"}).json()
    pack_uri = next(
        s["outputs"][0]["uri"] for s in started["steps"] if s["step"] == "package"
    )
    body = client.get(f"{API_PREFIX}/lineage", params={"uri": pack_uri}).json()

    assert body["provenance"], "출처가 비어 있다"
    assert body["lineage"], "계보가 비어 있다"
    assert body["classification"] in ("public", "internal", "confidential", "restricted")


def test_datapack_list_uri_feeds_the_lineage_endpoint(client) -> None:
    """목록에서 계보로 «클릭 한 번»에 넘어가는가.

    카탈로그 포인터와 팩 자체를 같은 필드에 담으면 목록은 멀쩡한데 계보만
    비어서 나온다 — 화면에서만 드러나는 종류의 어긋남이다.
    """
    client.post(f"{API_PREFIX}/runs", json={"partition": "2026-08-01|handbook"})
    packs = client.get(f"{API_PREFIX}/datapacks").json()
    assert packs, "발행된 팩이 없다"

    view = client.get(f"{API_PREFIX}/lineage", params={"uri": packs[0]["uri"]})
    assert view.status_code == 200, view.text
    assert view.json()["pack_id"] == packs[0]["pack_id"]
    assert view.json()["classification"] == packs[0]["classification"]


def test_unknown_run_is_a_404_not_an_empty_success(client) -> None:
    assert client.get(f"{API_PREFIX}/runs/does-not-exist").status_code == 404


def test_search_returns_hits_that_point_back_to_chunks(client) -> None:
    client.post(f"{API_PREFIX}/runs", json={"partition": "2026-08-01|handbook"})
    body = client.post(f"{API_PREFIX}/search", json={"query": "계보", "limit": 3}).json()
    assert body["dimension"] == 384
    assert all("#" in hit["chunk_id"] for hit in body["hits"])
