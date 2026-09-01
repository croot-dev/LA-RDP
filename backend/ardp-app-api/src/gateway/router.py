"""컴포넌트별 게이트웨이 라우트를 구성한다."""

from __future__ import annotations

from fastapi import APIRouter

from .client import create_forward_handler
from .config import GatewaySettings, configured_components

# 브라우저에서 사용하는 HTTP 메서드만 중계한다.
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


def build_gateway_router(settings: GatewaySettings) -> APIRouter:
    """설정된 컴포넌트 경로를 중계하는 라우터를 생성한다."""
    router = APIRouter()

    for component in configured_components(settings):
        handler = create_forward_handler(
            component.name,
            component.base_url,
        )

        # 메서드마다 라우트를 따로 등록한다. 한 라우트에 메서드 다섯을 실으면
        # FastAPI 가 operationId 를 라우트 «이름 + 경로 + 첫 메서드»로 만들어
        # 다섯이 같은 값을 갖고, 코드 생성기가 그중 하나만 남긴다.
        for method in METHODS:
            router.add_api_route(
                f"{component.gateway_prefix}/{{rest:path}}",
                handler,
                methods=[method],
                name=f"{component.name}_{method.lower()}",
                summary=(f"{method} {component.gateway_prefix}/* → {component.base_url}"),
                tags=[component.name],
                response_model=None,
                include_in_schema=False,
            )

    return router


__all__ = ["METHODS", "build_gateway_router"]
