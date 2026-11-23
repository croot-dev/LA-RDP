"""Gateway 라우팅과 Swagger가 공유하는 컴포넌트 설정."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic_settings import BaseSettings, SettingsConfigDict


class GatewaySettings(BaseSettings):
    """컴포넌트 주소와 Gateway 경로를 환경변수에서 읽는다."""

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    connector_url: str
    connector_prefix: str
    governance_url: str
    governance_prefix: str
    packager_url: str
    packager_prefix: str
    #: extractor 는 오케스트레이터가 «보내는» 컴포넌트지만, 화면 · Swagger 에서 그 표면
    #: (/health · /{run}/execute)을 보기 위해 중계 표에도 둔다.
    #: URL 키는 [handler] 절과 같은 것.
    extractor_url: str
    extractor_prefix: str
    dce_url: str
    dce_prefix: str
    #: governance-builder — 파이프라인 밖. 화면이 빌드를 시작 · 조회 · 취소한다.
    gd_url: str
    gd_prefix: str
    handler_callback_url: str
    handler_prefix: str
    outsourced_timeout_s: float
    component_spec_timeout_s: float = 1.5
    component_spec_cache_ttl_s: float = 60.0


@dataclass(frozen=True)
class ComponentDefinition:
    """컴포넌트의 내부 주소와 외부 공개 경로를 연결한다."""

    name: str
    base_url: str
    gateway_prefix: str
    openapi_path: str = "/openapi.json"


_COMPONENT_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("connector", "connector_url", "connector_prefix"),
    ("governance", "governance_url", "governance_prefix"),
    ("packager", "packager_url", "packager_prefix"),
    ("extractor", "extractor_url", "extractor_prefix"),
    ("domain-context", "dce_url", "dce_prefix"),
    ("governance-builder", "gd_url", "gd_prefix"),
    ("handler", "handler_callback_url", "handler_prefix"),
)


def configured_components(settings: GatewaySettings) -> tuple[ComponentDefinition, ...]:
    """설정된 컴포넌트를 Gateway와 Swagger가 사용하는 동일한 형태로 반환한다."""

    return tuple(
        ComponentDefinition(
            name=name,
            base_url=str(getattr(settings, url_field)).rstrip("/"),
            gateway_prefix=str(getattr(settings, prefix_field)).rstrip("/"),
        )
        for name, url_field, prefix_field in _COMPONENT_FIELDS
    )


__all__ = ["ComponentDefinition", "GatewaySettings", "configured_components"]
