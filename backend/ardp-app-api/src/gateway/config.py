"""게이트웨이 라우팅과 Swagger 가 공유하는 컴포넌트 설정."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic_settings import BaseSettings, SettingsConfigDict


class GatewaySettings(BaseSettings):
    """중계 대상의 내부 주소(`*_url`)와 공개 경로(`*_prefix`). 소스는 루트 `.env`."""

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    connector_url: str
    connector_prefix: str
    governance_url: str
    governance_prefix: str
    packager_url: str
    packager_prefix: str
    #: extractor 는 handler 가 작업을 보내는 컴포넌트지만, 화면 · Swagger 에서
    #: `/health` · `/{module_id}/execute` 를 확인하려고 중계 대상에도 둠.
    #: 주소 키는 handler 와 같은 `ARDP_EXTRACTOR_URL`.
    extractor_url: str
    extractor_prefix: str
    #: domain-context. 의미 분석 · 관계 분석 두 모듈이 같은 주소.
    dce_url: str
    dce_prefix: str
    #: governance-builder. 파이프라인 밖이라 화면이 빌드 시작 · 조회 · 취소를 직접 호출.
    gd_url: str
    gd_prefix: str
    #: handler 의 작업 API · 콜백 수신 주소(:3071). Dagster UI 주소(`ARDP_HANDLER_URL`)가 아님.
    handler_callback_url: str
    handler_prefix: str
    #: 모든 중계 요청의 httpx 타임아웃(초). 이름과 달리 외주 컴포넌트 전용이 아님.
    outsourced_timeout_s: float
    #: 컴포넌트 OpenAPI 조회 타임아웃(초).
    component_spec_timeout_s: float = 1.5
    #: 컴포넌트 OpenAPI 캐시 유지 시간(초).
    component_spec_cache_ttl_s: float = 60.0


@dataclass(frozen=True)
class ComponentDefinition:
    """컴포넌트 내부 주소(`base_url`)와 공개 경로(`gateway_prefix`)의 짝."""

    name: str
    base_url: str
    gateway_prefix: str
    openapi_path: str = "/openapi.json"


#: `(컴포넌트 이름, 주소 필드, 접두사 필드)`. 이름은 `/docs/specs/{name}` 과 라우트 태그에 사용.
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
    """전체 중계 대상 정의. 끝 `/` 를 뗀 값.

    게이트웨이와 Swagger 가 같은 목록을 쓰도록 한 곳에서 생성.
    """

    return tuple(
        ComponentDefinition(
            name=name,
            base_url=str(getattr(settings, url_field)).rstrip("/"),
            gateway_prefix=str(getattr(settings, prefix_field)).rstrip("/"),
        )
        for name, url_field, prefix_field in _COMPONENT_FIELDS
    )


__all__ = ["ComponentDefinition", "GatewaySettings", "configured_components"]
