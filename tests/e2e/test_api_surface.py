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

import json
import os
from pathlib import Path

import httpx
import pytest

os.environ.setdefault("ARDP_CONNECTOR_PREFIX", "/data-connector")
os.environ.setdefault("ARDP_GOVERNANCE_PREFIX", "/governance")
os.environ.setdefault("ARDP_PACKAGER_PREFIX", "/packager")
os.environ.setdefault("ARDP_ORCHESTRATOR_PREFIX", "/jobs/definitions")

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402
from src.gateway.config import GatewaySettings, configured_components  # noqa: E402
from src.main import API_PREFIX, create_app  # noqa: E402

REPO = Path(__file__).resolve().parents[2]


def routes():
    """중계 표 — `(접두사, 컴포넌트 주소, 이름)`. 주소는 `.env` 가 정한다."""
    return tuple(
        (component.gateway_prefix, component.base_url, component.name)
        for component in configured_components(GatewaySettings())
    )


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def api(app):
    """**컨텍스트로 들어간다** — `app.state.http_client` 는 lifespan 에서 생긴다.

    안 들어가면 중계 핸들러가 없는 속성을 읽어 전부 500 이 된다. 그러면 「뒤가
    죽었다」와 「테스트가 앱을 안 띄웠다」가 같은 코드로 보인다.
    """
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def component(app):
    """컴포넌트가 «무엇을 받았는지» 기록하고 정해진 답을 돌려준다.

    ── 왜 `httpx.AsyncClient` 를 패치하지 않나 (PR #20) ─────────────
    전에는 클래스를 통째로 갈아 끼웠다. 지금 `ardp-app-api` 는 클라이언트를
    lifespan 에서 한 번 만들어 `app.state.http_client` 에 둔다. 클래스를 패치해도
    이미 만들어진 그 객체는 안 바뀌므로 요청이 대역에 닿지 않고, **`seen` 에는
    앞 요청의 기록이 남아 검사가 조용히 통과한다.**

    그래서 «앱이 실제로 쓰는 그 자리»를 갈아 끼운다.
    """
    seen: dict = {}

    def install(status: int = 200, payload=None, fail: Exception | None = None):
        seen.clear()

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["method"] = request.method
            seen["body"] = request.content.decode() if request.content else ""
            if fail is not None:
                raise fail
            return httpx.Response(status, json=payload if payload is not None else {"ok": True})

        app.state.http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        return seen

    return install


# ── (a) 표면 ─────────────────────────────────────────────────────────
def published_paths() -> set[str]:
    """**«열려 있는가»는 계약이 답한다.**

    앱의 라우트 목록을 훑지 않는다 — 라우터를 include 하면 프레임워크 버전마다
    내부 모양이 달라서, 검사가 우리 설계가 아니라 프레임워크 내부에 묶인다.

    PR #20 이후 `ardp-app-api` 는 `openapi_url=None` 으로 뜬다 (런타임 문서는
    `swagger.py` 가 컴포넌트별로 따로 보여준다). 합쳐진 계약은 빌드 시점에
    `tools/export_openapi.py` 가 만들고, **프론트가 타입을 뽑는 것이 그 파일**이다.
    """
    contract = REPO / "contracts" / "openapi.json"
    assert contract.exists(), f"계약이 없다: {contract} — make codegen 을 돌린다"
    return set(json.loads(contract.read_text(encoding="utf-8"))["paths"])


def test_every_declared_prefix_bypasses(api, component) -> None:
    """**접두사 아래는 «무엇이든» 지나간다.** 경로를 열거하지 않는다.

    컴포넌트가 엔드포인트를 하나 늘릴 때 여기를 고치지 않아도 되는 것이
    bypass 로 바꾼 이유다. 그래서 검사도 「이 경로가 열렸나」가 아니라
    **「이 접두사가 지나가나」**를 묻는다.

    **접두사는 떼고 넘긴다.** 그것은 게이트웨이 쪽 이름이지 컴포넌트의 경로가
    아니다 — 붙인 채로 넘기면 계약(`/api/v1/data-connector/connections` → 커넥터의
    `/connections`)과 어긋나 컴포넌트가 404 를 낸다.
    """
    declared = routes()
    assert declared, "중계 표가 비었다 — 빈 집합 위에서 통과하는 검사는 통과가 아니다"
    for prefix, base_url, _tag in declared:
        seen = component()
        deep = f"{API_PREFIX}{prefix}/anything/deep/path"
        assert api.get(deep).status_code != 404, f"접두사가 안 지나간다: {prefix}"
        assert seen["url"] == f"{base_url}/anything/deep/path", f"경로가 손상됐다: {prefix}"


def test_an_unknown_prefix_is_404(api) -> None:
    """**표에 없는 접두사는 열리지 않는다.** 그것이 「무엇을 중계하는가」의 전부다."""
    assert api.get(f"{API_PREFIX}/없는컴포넌트/x").status_code == 404


def test_the_job_submission_path_is_not_exposed(api) -> None:
    """**브라우저가 파이프라인 단계를 직접 띄울 이유가 없다** (ADR 0009 §5).

    `/jobs` · `/jobs/status` 는 오케스트레이터가 컴포넌트에 «직접» 보내는 자리다.
    화면에 여는 것은 지시서(`/jobs/definitions`)뿐이다.
    """
    prefixes = {prefix for prefix, _url, _tag in routes()}
    assert "/jobs" not in prefixes, "작업 제출 경로가 중계 표에 있다"
    assert "/jobs/definitions" in prefixes, "지시서 경로가 없다"


def test_dead_prefixes_are_gone(api) -> None:
    """삭제된 개념이 접두사로 남아 있으면 안 된다.

    bypass 는 «있는 접두사»를 전부 통과시키므로, 죽은 접두사가 남으면
    그 아래 무엇을 불러도 502 가 된다 — 「아직 없다」가 「뒤가 죽었다」로 보인다.
    """
    prefixes = {prefix for prefix, _url, _tag in routes()}
    for removed in ("/product", "/sources", "/runs", "/datapacks", "/lineage", "/search"):
        assert removed not in prefixes, f"삭제된 개념의 접두사가 남았다: {removed}"


def test_root_sends_a_human_to_the_docs(api) -> None:
    """첫인상이 404 이면 «포트/서버/경로» 셋을 구분할 수 없다."""
    response = api.get("/", follow_redirects=False)
    assert response.status_code == 307 and response.headers["location"] == "/docs"


def test_operator_conveniences_stay_out_of_the_contract() -> None:
    """`/` 리다이렉트·파비콘은 «사람 편의»지 계약이 아니다."""
    paths = published_paths()
    assert "/" not in paths and "/favicon.ico" not in paths


def test_every_prefix_shows_something_in_the_contract() -> None:
    """**중계하는 것이 계약에 보인다.**

    ── 어디를 보는가가 바뀌었다 (PR #20) ───────────────────────────
    전에는 «떠 있는 앱»의 `openapi.json` 을 봤다. 그때는 중계 라우트가 스키마에
    와일드카드로 남았고, 컴포넌트가 떠 있으면 런타임에 진짜 경로가 얹혔다.

    지금 `gateway/router.py` 는 중계 라우트를 `include_in_schema=False` 로 단다.
    런타임에 여러 스펙을 «따로» 보여주는 것이 `swagger.py` 의 일이 됐기 때문이다.
    그래서 앱의 스키마에는 `/health` 하나뿐이고, **합쳐진 계약은 빌드 시점에**
    `tools/export_openapi.py` 가 만든다.

    프론트가 타입을 뽑는 것은 그 «파일»이다. 그러니 검사도 그 파일을 봐야 한다 —
    떠 있는 앱을 보면 「프론트가 실제로 받는 것」과 다른 것을 검사하게 된다.

    **컴포넌트가 지금 떠 있는지로 검사하지 않는다.** 계약은 리포에 받아 둔
    스펙에서 나오므로 개발 PC 와 CI 의 결과가 갈리지 않는다.
    """
    contract = REPO / "contracts" / "openapi.json"
    assert contract.exists(), f"계약이 없다: {contract} — make codegen 을 돌린다"
    published = set(json.loads(contract.read_text(encoding="utf-8"))["paths"])

    declared = routes()
    assert declared, "중계 표가 비었다 — 빈 집합 위에서 통과하는 검사는 통과가 아니다"

    #: 스펙을 아직 못 받아 둔 컴포넌트는 계약에 자리가 없다. 그것은 「없다」이지
    #: 「깨졌다」가 아니다 — `--pull` 로 받아 두면 그때 들어온다.
    received = {
        path.stem.removesuffix(".openapi")
        for path in (REPO / "contracts" / "components").glob("*.openapi.json")
    }
    assert received, "받아 둔 컴포넌트 스펙이 하나도 없다 — 계약이 /health 하나로 줄어든다"

    for prefix, _url, name in declared:
        if name not in received:
            continue
        under = [path for path in published if path.startswith(f"{API_PREFIX}{prefix}/")]
        assert under, f"받아 둔 스펙이 있는데 계약에 안 얹혔다: {name} ({prefix})"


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
    # 접두사는 게이트웨이 쪽 이름이라 떼고 넘긴다 — 컴포넌트는 자기 경로를 루트에 연다.
    assert seen["url"].endswith("/connections")


def test_path_parameters_survive(api, component) -> None:
    seen = component()
    api.post(f"{API_PREFIX}/data-connector/scan/scan-abc123/cancel")
    assert seen["url"].endswith("/scan/scan-abc123/cancel")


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


def test_an_unreachable_component_is_a_502(api, component) -> None:
    """**「내가 잘못 눌렀나」와 「뒤가 죽었나」는 다른 코드다.**"""
    component(fail=httpx.ConnectError("connection refused"))

    response = api.get(f"{API_PREFIX}/data-connector/connections")
    assert response.status_code == 502
    #: **어느 컴포넌트가** 안 닿았는지가 메시지에 있어야 한다 — 넷이 중계되므로
    #: 「닿지 못했다」만으로는 넷 중 무엇인지 몰라 넷을 다 확인하게 된다.
    #:
    #: PR #20 이 형식을 바꿨다: 전에는 접두사와 주소를 실었고 지금은 컴포넌트
    #: 이름을 싣는다. **주소를 빼는 편이 낫다** — 502 본문은 브라우저까지 가고,
    #: 내부 주소는 화면이 알 필요가 없다 (규칙 4).
    detail = response.json()["detail"]
    assert "connector" in detail, f"어느 컴포넌트가 안 닿았는지 알 수 없다: {detail!r}"
