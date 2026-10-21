"""ardp-app-api 애플리케이션을 구성한다.

ardp-app-api는 프론트엔드의 단일 진입점으로 동작하며, 요청을 각 백엔드 컴포넌트로
전달한다. 인증, 관측 및 공통 오류 처리는 이 계층에서 일관되게 적용한다. 도메인 로직은
각 컴포넌트에서 처리하며 app-api에는 포함하지 않는다.

Storage 폴더 탐색과 ZIP 다운로드는 app-api에서 직접 제공한다.
각 컴포넌트의 OpenAPI 스키마는 런타임에 조회하여 `/docs/specs/{component}`로 제공한다.
스키마를 하나로 병합하거나 별도의 OpenAPI 파일을 생성하지 않는다.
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
from .storage_browser import build_storage_router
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
    """app-api 구성에 필요한 설정을 관리한다."""

    api: ApiSettings
    gateway: GatewaySettings
    observability: ObservabilitySettings

    @classmethod
    def from_env(cls) -> AppConfig:
        """환경변수와 `.env` 파일에서 설정을 생성한다."""
        return cls(
            api=ApiSettings(),
            gateway=GatewaySettings(),
            observability=ObservabilitySettings(),
        )


def create_app(config: AppConfig | None = None) -> FastAPI:
    """app-api FastAPI 애플리케이션을 생성한다.

    Args:
        config: 애플리케이션 구성에 사용할 설정. 전달하지 않으면 환경변수와
            `.env` 파일에서 설정을 읽는다.

    Returns:
        Gateway, Swagger UI, CORS 및 관측 설정이 적용된 FastAPI 애플리케이션.
    """
    resolved = config or AppConfig.from_env()

    @asynccontextmanager
    async def lifespan(started_app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient(
            timeout=resolved.gateway.outsourced_timeout_s,
        ) as http_client:
            started_app.state.http_client = http_client
            yield

    # 기본 OpenAPI endpoint를 비활성화하고 컴포넌트 선택형 Swagger UI를 사용한다.
    app = FastAPI(
        title="ARDP Platform API",
        version="1",
        description="AI Ready Data Platform — 프론트가 보는 유일한 문",
        openapi_url=None,
        lifespan=lifespan,
    )

    # 브라우저는 app-api만 호출하므로 CORS 정책도 이 계층에서 관리한다.
    # 인증 정보 전달을 지원하기 위해 wildcard origin은 사용하지 않는다.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.api.origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 운영 편의를 위한 endpoint는 API 계약에서 제외한다.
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

    # 컴포넌트 Gateway route를 등록한다.
    app.include_router(build_gateway_router(resolved.gateway), prefix=API_PREFIX)
    app.include_router(build_storage_router(), prefix=API_PREFIX)

    # app-api와 컴포넌트별 OpenAPI를 선택할 수 있는 Swagger UI를 등록한다.
    app.include_router(
        build_swagger_router(
            app,
            configured_components(resolved.gateway),
            api_prefix=API_PREFIX,
            timeout=resolved.gateway.component_spec_timeout_s,
            cache_ttl=resolved.gateway.component_spec_cache_ttl_s,
        )
    )

    # 관측 모듈이 설치되지 않았거나 비활성화된 경우에도 애플리케이션은 정상 기동한다.
    app.state.observability_enabled = configure_observability(app, resolved.observability)
    return app


# Uvicorn 애플리케이션 진입점.
app = create_app()
