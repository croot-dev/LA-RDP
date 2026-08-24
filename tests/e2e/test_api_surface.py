"""`ardp-app-api` 의 표면 — **프론트가 보는 것이 이것뿐인가.**

`ardp-app-api` 는 프록시다. 그래서 여기서 검사하는 것은 «무엇을 계산하는가»가 아니라
**«무엇을 열어 두었는가»와 «어떻게 중계하는가»**다.

  (a) 접두사가 `/api/v1` 아래에서 **통째로** 지나간다 (bypass)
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

from ardp.app.api.gateway import ROUTES  # noqa: E402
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


def test_every_declared_prefix_bypasses(api, component) -> None:
    """**접두사 아래는 «무엇이든» 지나간다.** 경로를 열거하지 않는다.

    컴포넌트가 엔드포인트를 하나 늘릴 때 여기를 고치지 않아도 되는 것이
    bypass 로 바꾼 이유다. 그래서 검사도 「이 경로가 열렸나」가 아니라
    **「이 접두사가 지나가나」**를 묻는다.
    """
    assert ROUTES, "중계 표가 비었다 — 빈 집합 위에서 통과하는 검사는 통과가 아니다"
    for prefix, _field, _tag in ROUTES:
        seen = component()
        deep = f"{API_PREFIX}{prefix}/anything/deep/path"
        assert api.get(deep).status_code != 404, f"접두사가 안 지나간다: {prefix}"
        assert seen["url"].endswith("/anything/deep/path"), f"경로가 손상됐다: {prefix}"


def test_an_unknown_prefix_is_404(api) -> None:
    """**표에 없는 접두사는 열리지 않는다.** 그것이 「무엇을 중계하는가」의 전부다."""
    assert api.get(f"{API_PREFIX}/없는컴포넌트/x").status_code == 404


def test_the_job_submission_path_is_not_exposed(api) -> None:
    """**브라우저가 파이프라인 단계를 직접 띄울 이유가 없다** (ADR 0009 §5).

    `/jobs` · `/jobs/status` 는 오케스트레이터가 컴포넌트에 «직접» 보내는 자리다.
    화면에 여는 것은 지시서(`/jobs/definitions`)뿐이다.
    """
    prefixes = {prefix for prefix, _f, _t in ROUTES}
    assert "/jobs" not in prefixes, "작업 제출 경로가 중계 표에 있다"
    assert "/jobs/definitions" in prefixes, "지시서 경로가 없다"


def test_dead_prefixes_are_gone(api) -> None:
    """삭제된 개념이 접두사로 남아 있으면 안 된다.

    bypass 는 «있는 접두사»를 전부 통과시키므로, 죽은 접두사가 남으면
    그 아래 무엇을 불러도 502 가 된다 — 「아직 없다」가 「뒤가 죽었다」로 보인다.
    """
    prefixes = {prefix for prefix, _f, _t in ROUTES}
    for removed in ("/product", "/sources", "/runs", "/datapacks", "/lineage", "/search"):
        assert removed not in prefixes, f"삭제된 개념의 접두사가 남았다: {removed}"


def test_root_sends_a_human_to_the_docs(api) -> None:
    """첫인상이 404 이면 «포트/서버/경로» 셋을 구분할 수 없다."""
    response = api.get("/", follow_redirects=False)
    assert response.status_code == 307 and response.headers["location"] == "/docs"


def test_operator_conveniences_stay_out_of_the_contract(api) -> None:
    schema = api.get(f"{API_PREFIX}/openapi.json").json()
    assert "/" not in schema["paths"] and "/favicon.ico" not in schema["paths"]


def test_bypass_paths_are_not_in_the_schema(api) -> None:
    """**와일드카드를 계약에 싣지 않는다.**

    `/data-connector/{rest}` 가 스키마에 있으면 프론트는 그것을 «부를 수 있는
    경로»로 읽고 생성된 클라이언트에 함수가 하나 생긴다. 부를 수 없는 함수다.

    ⚠️ 대가 — 개별 경로가 계약에 안 남는다. 프론트가 「무엇을 부를 수 있는가」를
    타입에서 못 읽는다. 갚는 방법은 각 컴포넌트가 «자기» openapi 를 내고
    그것을 합치는 것이다. 아직 안 했다.
    """
    paths = published_paths(api)
    assert not any("{rest" in p for p in paths), "와일드카드가 계약에 실렸다"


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
    #: 어느 «접두사»가 안 닿았는지가 메시지에 있어야 한다 — 컴포넌트가 넷이면
    #: 「닿지 못했다」만으로는 넷 중 무엇인지 몰라 넷을 다 확인하게 된다.
    detail = response.json()["detail"]
    assert "/data-connector" in detail and "http://" in detail
