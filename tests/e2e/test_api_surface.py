"""`ardp-app-api` 의 표면 — **프론트가 보는 것이 이것뿐인가.**

`ardp-app-api` 는 프록시다. 그래서 여기서 검사하는 것은 «무엇을 계산하는가»가 아니라
**«무엇을 열어 두었는가»와 «어떻게 중계하는가»**다.

  (a) 정의서의 경로가 `/api/v1` 아래에 그대로 열려 있다
  (b) 본문을 열어 보지 않고 그대로 넘긴다 — `ardp-app-api` 가 필드를 떨어뜨리면 화면에서만 보인다
  (c) 컴포넌트의 상태 코드가 그대로 올라온다 — 4xx 를 500 으로 바꾸면 원인이 흐려진다
  (d) 컴포넌트가 죽으면 **502** 다 — 「내가 잘못 눌렀나」와 구분되어야 한다
  (e) 파이프라인 단계(`/step`)는 열지 «않는다»

컴포넌트를 실제로 띄우지 않는다. 중계 자체가 검사 대상이므로 응답을 흉내낸다 —
컴포넌트의 동작은 `tests/unit/test_connector_api.py` 가 이미 본다.
"""

from __future__ import annotations

import httpx
import pytest

pytest.importorskip("fastapi")

from ardp.app.api.gateway import CONNECTOR_ROUTES  # noqa: E402
from ardp.app.api.main import API_PREFIX, create_app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture
def api():
    return TestClient(create_app(), raise_server_exceptions=False)


@pytest.fixture
def component(monkeypatch):
    """컴포넌트가 «무엇을 받았는지» 기록하고 정해진 답을 돌려준다."""
    seen: dict = {}

    def install(status: int = 200, payload=None):
        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["method"] = request.method
            seen["body"] = request.content.decode() if request.content else ""
            return httpx.Response(status, json=payload if payload is not None else {"ok": True})

        real = httpx.AsyncClient

        def factory(**kwargs):
            return real(transport=httpx.MockTransport(handler), **kwargs)

        monkeypatch.setattr(httpx, "AsyncClient", factory)
        return seen

    return install


# ── (a) 표면 ─────────────────────────────────────────────────────────
def published_paths(api) -> set[str]:
    """**«열려 있는가»는 계약이 답한다.**

    앱의 라우트 목록을 훑지 않는다 — 라우터를 include 하면 프레임워크 버전마다
    내부 모양이 달라서, 검사가 우리 설계가 아니라 프레임워크 내부에 묶인다.
    프론트가 보는 것은 어차피 `openapi.json` 이다.
    """
    return set(api.get(f"{API_PREFIX}/openapi.json").json()["paths"])


def test_every_declared_route_is_open(api) -> None:
    paths = published_paths(api)
    for _method, path in CONNECTOR_ROUTES:
        assert f"{API_PREFIX}{path}" in paths, f"정의서의 URI 가 열려 있지 않다: {path}"


def test_the_pipeline_step_is_not_exposed(api) -> None:
    """**브라우저가 파이프라인 단계를 직접 띄울 이유가 없다.**"""
    assert f"{API_PREFIX}/data-connector/step" not in published_paths(api)


def test_dead_routes_are_gone(api) -> None:
    """500 을 내는 라우트를 남기면 「내가 잘못 눌렀나」와 「아직 없다」가 섞인다."""
    paths = published_paths(api)
    for removed in ("/product", "/sources", "/runs", "/datapacks", "/lineage", "/search"):
        assert f"{API_PREFIX}{removed}" not in paths, f"삭제된 개념의 라우트가 남았다: {removed}"


def test_root_sends_a_human_to_the_docs(api) -> None:
    """첫인상이 404 이면 «포트/서버/경로» 셋을 구분할 수 없다."""
    response = api.get("/", follow_redirects=False)
    assert response.status_code == 307 and response.headers["location"] == "/docs"


def test_operator_conveniences_stay_out_of_the_contract(api) -> None:
    schema = api.get(f"{API_PREFIX}/openapi.json").json()
    assert "/" not in schema["paths"] and "/favicon.ico" not in schema["paths"]


def test_health_speaks_only_for_the_api(api) -> None:
    """뒤쪽 상태를 모아 보여주면 `ardp-app-api` 의 건강이 컴포넌트의 건강에 묶인다."""
    body = api.get(f"{API_PREFIX}/health").json()
    assert body["status"] == "ok" and body["component"] == "app-api"


# ── (b) 그대로 넘긴다 ────────────────────────────────────────────────
def test_the_body_is_forwarded_untouched(api, component) -> None:
    """**`ardp-app-api` 가 필드를 떨어뜨리면 화면에서만 보인다.**"""
    seen = component()
    sent = {"name": "고객상담 NAS", "root_path": "/data/consulting", "미래필드": 1}
    api.post(f"{API_PREFIX}/data-connector/connections", json=sent)

    import json

    assert json.loads(seen["body"]) == sent, "`ardp-app-api` 가 본문을 손댔다"
    assert seen["url"].endswith("/data-connector/connections")


def test_path_parameters_survive(api, component) -> None:
    seen = component()
    api.post(f"{API_PREFIX}/data-connector/scan/scan-abc123/cancel")
    assert seen["url"].endswith("/data-connector/scan/scan-abc123/cancel")


def test_the_response_comes_back_untouched(api, component) -> None:
    component(200, {"files": [{"id": "f-1", "path": "a.pdf"}], "total": 237})
    body = api.post(f"{API_PREFIX}/data-connector/spec-files", json={"spec_id": "s"}).json()
    assert body["total"] == 237 and body["files"][0]["path"] == "a.pdf"


# ── (c) · (d) 오류 ───────────────────────────────────────────────────
def test_a_component_4xx_stays_4xx(api, component) -> None:
    """4xx 를 500 으로 바꾸면 「고객 입력이 틀렸다」가 「우리가 깨졌다」로 보인다."""
    component(400, {"detail": "확정할 파일이 없다"})
    response = api.post(f"{API_PREFIX}/data-connector/apply", json={"spec_id": "s"})
    assert response.status_code == 400
    assert response.json()["detail"] == "확정할 파일이 없다"


def test_a_component_404_stays_404(api, component) -> None:
    component(404, {"detail": "수집 정의를 찾지 못했다"})
    assert api.post(f"{API_PREFIX}/data-connector/apply", json={"spec_id": "x"}).status_code == 404


def test_an_unreachable_component_is_a_502(api, monkeypatch) -> None:
    """**「내가 잘못 눌렀나」와 「뒤가 죽었나」는 다른 코드다.**"""

    def handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    real = httpx.AsyncClient
    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )

    response = api.get(f"{API_PREFIX}/data-connector/connections")
    assert response.status_code == 502
    assert "DataConnector" in response.json()["detail"]
