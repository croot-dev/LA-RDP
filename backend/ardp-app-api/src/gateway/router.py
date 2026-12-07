"""컴포넌트별 게이트웨이 라우트."""

from __future__ import annotations

from fastapi import APIRouter

from .client import create_forward_handler
from .config import GatewaySettings, configured_components

#: 중계하는 HTTP 메서드. 브라우저가 쓰는 메서드만 허용.
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


def build_gateway_router(settings: GatewaySettings) -> APIRouter:
    """컴포넌트마다 `{gateway_prefix}/{rest:path}` 를 중계하는 라우터."""
    router = APIRouter()

    for component in configured_components(settings):
        handler = create_forward_handler(
            component.name,
            component.base_url,
        )

        # 메서드마다 라우트를 분리 등록. 한 라우트에 여러 메서드를 실으면 FastAPI 가
        # 같은 operationId 를 만들어 코드 생성기가 하나만 남기기 때문.
        # 현재는 `include_in_schema=False` 라 OpenAPI 에 미노출.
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
