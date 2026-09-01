"""관측 조립 — **SDK 를 고르는 곳은 `ardp-app-api` 하나다.**

`ardp-core` 는 OpenTelemetry **API** 만 안다. API 는 SDK 가 없으면 no-op 이므로
계측 코드는 어디에나 둘 수 있지만, exporter·샘플러·리소스를 «고르는» 일은
설정을 읽는 곳의 일이다. ADR 0004 로 그 자리가 `ardp-autoconfigure` 에서
여기(`ardp-app-api`)로 옮겨 왔다 — `test_11_observability` 가 그것을 검사한다.

설정은 루트 `.env` 하나다. 값이 여기 없으면 그 값은 «존재하지 않는다».

── 켜지지 않았을 때 «조용히» 넘어가는 이유 ─────────────────────────
관측은 선택이다. SDK 를 안 깔았다고 `ardp-app-api` 가 안 뜨면 개발자는 관측을 끄는 대신
코드를 지운다. 대신 켰는지 여부를 «돌려준다» — 부팅 로그와 /health 가
그것을 말할 수 있어야, 대시보드가 빈 것을 보고 나서야 아는 사고를 막는다.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class ObservabilitySettings(BaseSettings):
    """`.env` 의 `ARDP_OTEL_*`. **이 세 값이 관측 설정의 전부다.**"""

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    #: off  — 계측은 돌지만 아무 데도 안 보낸다 (API 의 no-op)
    #: console — 콘솔로 스팬을 찍는다. collector 가 필요 없다 (`make trace`)
    #: otlp — otel_endpoint 로 보낸다 (`make infra-up`)
    otel_exporter: Literal["off", "console", "otlp"] = "off"
    #: **기본값을 두지 않는다** — 코드에 박힌 주소가 되고, 「교체 = `.env` 한 줄」이
    #: 거짓이 된다. 더 나쁜 것은 키를 빠뜨려도 조용히 뜨는 것이다 (규칙 2).
    otel_endpoint: str
    otel_service_name: str = "ardp"


def _exporter(settings: ObservabilitySettings) -> Any:
    """고른 exporter 하나. 없으면 None — 호출한 쪽이 «껐다»로 읽는다."""
    if settings.otel_exporter == "console":
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter

        return ConsoleSpanExporter()
    if settings.otel_exporter == "otlp":
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

        return OTLPSpanExporter(endpoint=settings.otel_endpoint)
    return None


def configure(app: Any = None, settings: ObservabilitySettings | None = None) -> bool:
    """`.env` 가 고른 대로 SDK 를 조립한다. **켜졌으면 True 를 돌려준다.**

    `app` 을 주면 HTTP 요청을 트레이스의 «뿌리»로 만든다. 이것이 없으면
    `POST /runs` 로 시작한 실행의 스팬이 부모 없이 떠 있고, 「어느 요청이
    이 파이프라인을 돌렸나」를 시각으로 맞춰야 한다.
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
