"""컴포넌트별 게이트웨이 라우트를 구성한다."""

from __future__ import annotations

from ardp.app.api.gateway.client import create_forward_handler
from fastapi import APIRouter
from pydantic_settings import BaseSettings, SettingsConfigDict

# 브라우저에서 사용하는 HTTP 메서드만 중계한다.
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


class GatewaySettings(BaseSettings):
    """게이트웨이가 중계할 컴포넌트 주소와 요청 제한 시간을 관리한다."""

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    connector_url: str
    connector_prefix: str
    governance_url: str
    governance_prefix: str
    packager_url: str
    packager_prefix: str
    orchestrator_url: str
    orchestrator_prefix: str
    outsourced_timeout_s: float

    #: 컴포넌트의 `/openapi.json` 을 받아 올 때만 쓰는 제한 시간. 중계(`outsourced_timeout_s`)
    #: 와 «다른 값»이다 — 중계는 오래 걸려도 기다려야 하지만, 문서를 그리려고 안 뜬
    #: 형제를 60초 기다리면 `/docs` 가 안 열린 것과 같다.
    component_spec_timeout_s: float = 1.5


# URL 설정 필드, Prefix 설정 필드, 내부 태그의 연결만 코드에서 관리한다.
_ROUTE_SETTINGS: tuple[tuple[str, str, str], ...] = (
    ("connector_url", "connector_prefix", "data-connector"),
    ("governance_url", "governance_prefix", "governance"),
    ("packager_url", "packager_prefix", "packager"),
    ("orchestrator_url", "orchestrator_prefix", "jobs"),
)


def configured_routes(settings: GatewaySettings) -> tuple[tuple[str, str, str], ...]:
    """설정값을 라우터가 사용할 Prefix, URL, 태그 목록으로 변환한다."""
    return tuple(
        (
            str(getattr(settings, prefix_field)).rstrip("/"),
            str(getattr(settings, url_field)).rstrip("/"),
            tag,
        )
        for url_field, prefix_field, tag in _ROUTE_SETTINGS
    )


def build_gateway_router(settings: GatewaySettings | None = None) -> APIRouter:
    """설정된 컴포넌트 경로를 중계하는 라우터를 생성한다."""
    resolved = settings or GatewaySettings()
    router = APIRouter()

    for prefix, base_url, tag in configured_routes(resolved):
        handler = create_forward_handler(base_url, prefix, resolved.outsourced_timeout_s)

        # 메서드마다 라우트를 따로 등록한다. 한 라우트에 메서드 다섯을 실으면
        # FastAPI 가 operationId 를 라우트 «이름 + 경로 + 첫 메서드»로 만들어
        # 다섯이 같은 값을 갖고, 코드 생성기가 그중 하나만 남긴다.
        for method in METHODS:
            router.add_api_route(
                f"{prefix}/{{rest:path}}",
                handler,
                methods=[method],
                name=f"{tag}_{method.lower()}",
                summary=f"{method} {prefix}/* → {base_url}",
                tags=[tag],
                response_model=None,
                include_in_schema=True,
            )

    return router


__all__ = ["METHODS", "GatewaySettings", "build_gateway_router", "configured_routes"]
