"""OpenTelemetry SDK 조립. SDK 를 고르는 곳은 `ardp-app-api` 하나뿐.

exporter · 리소스 선택은 설정을 읽는 쪽의 일. 다른 곳에서 SDK 를 조립하면
`tests/architecture/test_11_observability.py` 가 실패.

관측은 선택 사항이라 SDK 가 없거나 꺼져 있어도 기동은 계속함. SDK 부재로 기동이
실패하면 개발자가 관측을 끄는 대신 코드를 지우기 때문. 대신 활성 여부를 반환해
`/health` 의 `observability` 로 노출. 대시보드가 빈 것을 보고서야 아는 사고 방지 목적.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class ObservabilitySettings(BaseSettings):
    """`.env` 의 `ARDP_OTEL_*` 관측 설정 전체."""

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    #: `off` 계측만 하고 전송 안 함. `console` 스팬을 콘솔에 출력, collector 불필요.
    #: `otlp` `otel_endpoint` 로 전송.
    otel_exporter: Literal["off", "console", "otlp"] = "off"
    #: 기본값 없음. 코드에 주소를 박지 않고, 키 누락 시 기동 단계에서 실패시키기 위함
    #: (CLAUDE.md 5장).
    otel_endpoint: str
    otel_service_name: str = "ardp"


def _exporter(settings: ObservabilitySettings) -> Any:
    """`otel_exporter` 에 해당하는 span exporter. `off` 면 `None`.

    SDK 패키지가 없으면 `ImportError`. 호출부가 비활성으로 처리.
    """
    if settings.otel_exporter == "console":
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter

        return ConsoleSpanExporter()
    if settings.otel_exporter == "otlp":
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

        return OTLPSpanExporter(endpoint=settings.otel_endpoint)
    return None


def configure(app: Any = None, settings: ObservabilitySettings | None = None) -> bool:
    """`.env` 설정대로 SDK 를 조립하고 활성 여부 반환.

    `app` 을 주면 FastAPI 요청을 트레이스의 루트 스팬으로 계측. 없으면 요청 처리 중
    생긴 스팬이 부모 없이 남아 어느 요청이 일으킨 작업인지 추적 불가.
    FastAPI 계측 패키지만 없으면 SDK 는 켠 채 `True` 반환.

    Args:
        app: 계측할 FastAPI 앱. `None` 이면 요청 계측 생략.
        settings: 관측 설정. 미지정 시 `ObservabilitySettings()`.

    Returns:
        exporter 를 연결했으면 `True`. 꺼져 있거나 SDK 가 없으면 `False`.
    """
    settings = settings or ObservabilitySettings()
    try:
        exporter = _exporter(settings)
    except ImportError:
        return False
    if exporter is None:
        return False

    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create({"service.name": settings.otel_service_name})
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    if app is not None:
        try:
            from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        except ImportError:
            return True
        FastAPIInstrumentor.instrument_app(
            app, excluded_urls="health,docs,openapi.json,favicon.ico"
        )
    return True


__all__ = ["ObservabilitySettings", "configure"]
