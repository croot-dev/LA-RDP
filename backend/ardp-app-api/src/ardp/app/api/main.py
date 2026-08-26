"""`ardp-app-api` — **프론트가 보는 유일한 백엔드.**

브라우저는 컴포넌트의 주소를 모른다. `ardp-app-api` 만 안다. 그래서 컴포넌트를 옮기거나
바꾸는 것이 화면 코드와 무관해지고, 인증·관측·에러 형식이 한 곳에서 정해진다.

    브라우저 ──REST──▶ `ardp-app-api` ──▶ DataConnector 컴포넌트 API
                            └─▶ (외주 컨테이너 · 오케스트레이터 — 붙는 대로)

── `ardp-app-api` 는 프록시다 ────────────────────────────────────────────────
여기에 도메인 로직이 없다. 판단이 생기는 순간 「화면이 부를 때」와 「다른 것이
부를 때」가 갈리고, 컴포넌트를 검증해 놓고도 화면에서 다르게 동작한다.
`test_12_api_is_a_proxy` 가 그것을 검사한다.

── 사라진 라우트들 (ADR 0004) ──────────────────────────────────────
`/product` · `/sources` · `/runs` · `/datapacks` · `/lineage` · `/search` 가 있었다.
전부 삭제된 것에 기대고 있었다 — 제품 오버레이(`ctx.product`), `JobRunnerPort`,
관계형·벡터 저장소. **되살리지 않고 지운다.**

500 을 내는 라우트를 남겨 두면 화면은 「내가 잘못 눌렀나」와 「아직 없다」를
구분하지 못한다. 없는 것은 없어야 한다. DataPack 목록·계보는 그것을 소유하는
컴포넌트가 생길 때 그 컴포넌트로 중계하며 돌아온다.

── 부팅이 «지연»인 이유 ────────────────────────────────────────────
`tools/export_openapi.py` 는 스키마만 필요하다. import 시점에 조립하면 계약을
뽑는 데 인프라가 필요해지고, 그러면 CI 의 계약 검사가 «가끔 도는 것»이 된다.
"""

from __future__ import annotations

from ardp.app.api.gateway.router import GatewaySettings, build_gateway_router, configured_routes
from ardp.app.api.gateway.spec import ComponentSpecs, merged_schema
from ardp.app.api.observability import configure as configure_observability
from ardp.app.api.settings import ApiSettings
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

API_PREFIX = "/api/v1"


class Health(BaseModel):
    """`ardp-app-api` 자신에 대한 것만 말한다.

    뒤쪽 컴포넌트의 상태를 여기서 모아 보여주면, `ardp-app-api` 가 그것들을 «폴링»하게 되고
    `ardp-app-api` 의 건강이 컴포넌트의 건강에 묶인다. 컴포넌트는 각자 `/health` 를 갖는다.
    """

    status: str
    component: str = "app-api"
    observability: bool = False


def create_app(settings: ApiSettings | None = None) -> FastAPI:
    resolved = settings or ApiSettings()
    # `openapi_url=None` 은 「계약이 없다」가 아니라 **「그 자리를 우리가 연다」**다.
    # FastAPI 가 붙여 주는 것은 «자기가 아는 것»뿐이라 중계 접두사가 와일드카드 네 줄로만
    # 보인다. 아래에서 컴포넌트 스펙을 얹은 것을 같은 주소로 낸다 (`gateway/spec.py`).
    # `app.openapi()` 는 손대지 않는다 — 계약 파일을 뽑는 도구가 그것을 쓰고, 거기에
    # 네트워크가 끼면 계약이 «형제가 떠 있을 때만» 만들어진다.
    app = FastAPI(
        title="ARDP Platform API",
        version="1",
        description="AI Ready Data Platform — 프론트가 보는 유일한 문",
        openapi_url=None,
    )

    # ── 브라우저가 들어오는 자리 ─────────────────────────────────
    # `ardp-app-api` 를 하나로 모은 값이 「인증·관측·에러 형식이 한 곳에서 정해진다」이므로,
    # 「누가 부를 수 있는가」도 여기서 정해진다. 컴포넌트(8100)는 이것을 모른다 —
    # 브라우저가 컴포넌트를 직접 부르지 않기 때문이다.
    #
    # `allow_origins=["*"]` 로 두지 않는다. 나중에 쿠키·인증 헤더가 붙는 순간
    # 와일드카드는 브라우저가 «거부»하고, 그때 이 줄이 원인이라는 것은
    # 로그인 기능을 만들면서야 드러난다.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── 운영자 편의 — **계약이 아니다** ───────────────────────────
    # include_in_schema=False 로 두어 contracts/openapi.json 에 들어가지 않게 한다.
    # 여기 있는 것은 «사람이 브라우저로 열었을 때»를 위한 것이고, 프론트가 소비하는
    # 계약이 아니다. 계약에 섞이면 편의를 하나 추가할 때마다 프론트가 재생성된다.
    @app.get("/", include_in_schema=False)
    def index() -> RedirectResponse:
        """루트에서 맨 404 를 보여주지 않는다.

        API 서버의 첫인상이 404 이면 «포트가 틀렸나 / 서버가 죽었나 / 경로가 틀렸나»를
        구분할 수 없다. 셋 다 똑같이 404 로 보이기 때문이다. 문서로 보내면
        그 세 질문이 한 번에 답해진다.
        """
        return RedirectResponse(url="/docs")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        """브라우저가 반드시 한 번 묻는다. 로그에 404 를 남기지 않는다."""
        return Response(status_code=204)

    @app.get(f"{API_PREFIX}/health", response_model=Health, tags=["system"])
    def health() -> Health:
        return Health(status="ok", observability=_observability_enabled)

    # ── 컴포넌트 중계 ─────────────────────────────────────────────
    gateway = GatewaySettings()
    app.include_router(build_gateway_router(gateway), prefix=API_PREFIX)

    # ── 계약 — 중계하는 컴포넌트의 것까지 얹어서 낸다 ─────────────
    # 접두사 아래가 통째로 지나가므로 `ardp-app-api` 가 «자기 힘으로» 아는 것은
    # 와일드카드 네 줄뿐이다. 컴포넌트가 내는 `/openapi.json` 을 받아 접두사 아래
    # 얹으면 그 자리에 진짜 경로가 들어온다. 안 뜬 컴포넌트는 와일드카드로 남는다 —
    # 형제 하나가 내려갔다고 문서가 안 열리면 그것은 독립 가동이 아니다.
    specs = ComponentSpecs(gateway.component_spec_timeout_s)

    @app.get(f"{API_PREFIX}/openapi.json", include_in_schema=False)
    async def openapi_schema() -> JSONResponse:
        routes = configured_routes(gateway)
        return JSONResponse(
            merged_schema(app.openapi(), routes, API_PREFIX, await specs.collect(routes))
        )

    @app.get("/docs", include_in_schema=False)
    async def docs() -> HTMLResponse:
        return get_swagger_ui_html(openapi_url=f"{API_PREFIX}/openapi.json", title=app.title)

    # 관측을 켤지는 `.env` 가 정한다. 조립이 아직 안 됐어도 `ardp-app-api` 는 뜨고,
    # 트레이스는 HTTP 부터 이어진다.
    globals()["_observability_enabled"] = configure_observability(app)
    return app


#: `/health` 가 참조한다. `create_app` 이 값을 채운다 — 계측을 켠 «결과»이지 설정이 아니다.
_observability_enabled = False

#: uvicorn 진입점.
app = create_app()
