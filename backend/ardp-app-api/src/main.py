"""ardp-app-api 애플리케이션 조립.

프론트엔드의 단일 진입점. 요청을 각 백엔드 컴포넌트로 중계하고 CORS · 관측 · 공통 오류
응답을 이 계층에서 적용. 도메인 로직은 각 컴포넌트 담당이라 미포함(CLAUDE.md 3장).

컴포넌트 OpenAPI 는 런타임에 조회해 `/docs/specs/{component}` 로 제공. 스키마 병합이나
OpenAPI 파일 생성은 하지 않음.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel

from .gateway.config import GatewaySettings, configured_components
from .gateway.router import build_gateway_router
from .observability import ObservabilitySettings
from .observability import configure as configure_observability
from .settings import ApiSettings
from .swagger import build_swagger_router

API_PREFIX = "/api/v1"


class Health(BaseModel):
    """app-api의 상태를 나타낸다.

    하위 컴포넌트의 상태는 포함하지 않는다. 각 컴포넌트의 상태는 해당 컴포넌트가
    제공하는 health endpoint에서 확인한다.
    """

    status: str
    component: str = "app-api"
    observability: bool = False


@dataclass(frozen=True)
class AppConfig:
    """app-api 조립에 쓰는 설정 묶음."""

    api: ApiSettings
    gateway: GatewaySettings
    observability: ObservabilitySettings

    @classmethod
    def from_env(cls) -> AppConfig:
        """루트 `.env` 와 환경변수에서 읽은 설정."""
        return cls(
            api=ApiSettings(),
            gateway=GatewaySettings(),
            observability=ObservabilitySettings(),
        )


def create_app(config: AppConfig | None = None) -> FastAPI:
    """app-api FastAPI 애플리케이션.

    Args:
        config: 조립에 쓸 설정. 미지정 시 `AppConfig.from_env()`.

    Returns:
        게이트웨이 · Swagger UI · CORS · 관측이 적용된 애플리케이션.
    """
    resolved = config or AppConfig.from_env()

    @asynccontextmanager
    async def lifespan(started_app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            timeout=resolved.gateway.outsourced_timeout_s,
        ) as http_client:
            started_app.state.http_client = http_client
            yield

    # 기본 `/openapi.json` 비활성화. 문서는 `swagger.py` 의 컴포넌트 선택형 Swagger UI 가 제공.
    app = FastAPI(
        title="ARDP Platform API",
        version="1",
        description="AI Ready Data Platform — 프론트가 보는 유일한 문",
        openapi_url=None,
        lifespan=lifespan,
    )

    # 브라우저가 호출하는 주소가 app-api 하나라 CORS 도 여기서 관리.
    # `allow_credentials=True` 는 wildcard origin 과 함께 쓸 수 없어 허용 출처를 명시.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.api.origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 운영 편의용 경로. API 계약(OpenAPI)에서 제외.
    @app.get("/", include_in_schema=False)
    def index() -> RedirectResponse:
        """루트 요청을 Swagger UI로 이동한다."""
        return RedirectResponse(url="/docs")

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        """브라우저의 favicon 요청에 빈 응답을 반환한다."""
        return Response(status_code=204)

    @app.get(f"{API_PREFIX}/health", response_model=Health, tags=["system"])
    def health() -> Health:
        return Health(status="ok", observability=app.state.observability_enabled)

    app.include_router(build_gateway_router(resolved.gateway), prefix=API_PREFIX)

    app.include_router(
        build_swagger_router(
            app,
            configured_components(resolved.gateway),
            api_prefix=API_PREFIX,
            timeout=resolved.gateway.component_spec_timeout_s,
            cache_ttl=resolved.gateway.component_spec_cache_ttl_s,
        )
    )

    # 관측 SDK 미설치 · 비활성이어도 정상 기동. 활성 여부는 `/health` 의 `observability` 로 노출.
    app.state.observability_enabled = configure_observability(app, resolved.observability)
    return app


#: `uvicorn src.main:app` 진입점.
app = create_app()
