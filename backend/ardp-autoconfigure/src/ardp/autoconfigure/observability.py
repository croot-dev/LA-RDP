"""관측 배선 — **`observability.endpoint` 를 실제로 물리는 곳.**

여기까지 오기 전에는 `config/application.yaml` 에 `observability.enabled: true` 가
적혀 있었지만 **그것을 읽는 코드가 한 줄도 없었다.** 설정에만 있고 아무 일도 하지 않는
값은 «켜져 있다고 믿게 만드는» 함정이다 — 장애가 났을 때 대시보드를 열고 나서야
아무것도 안 들어왔다는 것을 안다.

── 왜 여기(autoconfigure)인가 ──────────────────────────────────────
SDK 를 고르는 것은 «인프라를 고르는 일»이다. 설정을 읽는 곳은 이 모듈뿐이라는 규칙
(test_02)이 이미 있고, 관측 백엔드 선택도 같은 종류의 결정이다.
`ardp-core` 는 OTel **API** 만 쓰며 SDK 가 없으면 no-op 로 동작한다.

── 왜 «포트»가 아닌가 ──────────────────────────────────────────────
`registry.yaml` 의 non_ports 에 근거가 적혀 있다 — OTel API 자체가 이미 벤더 중립
계약이라, 그 위에 포트를 얹으면 교체 가능성은 그대로인데 결합만 는다.
백엔드 교체는 Collector 의 exporter 설정이 보장한다.

── 조립 순서 ────────────────────────────────────────────────────────
    Environment 해석
      → configure(env)          ← 여기. 컴포넌트 조립 «전»에 켠다
        → 자동설정 후보 판정
          → 빈 생성 (스팬이 이미 잡힌다)

관측을 마지막에 켜면 «부팅 자체»가 안 보인다. 조립이 느리거나 실패할 때
그 구간이 트레이스에 없으면 원인을 찾을 수 없다.
"""

from __future__ import annotations

import logging
from typing import Any

#: 켜지 않았을 때 조용히 통과하기 위한 표식. 두 번 켜는 것도 막는다.
_CONFIGURED = False

PROTOCOLS = ("grpc", "http/protobuf")


class ObservabilityError(RuntimeError):
    """관측 설정이 틀렸다. **조용히 끄지 않는다.**

    「엔드포인트를 줬는데 exporter 가 설치되지 않았다」를 경고로 넘기면,
    운영에서 트레이스가 없는 것을 사고가 난 뒤에 안다.
    """


def configure_observability(env: Any) -> bool:
    """설정대로 TracerProvider 를 세운다. 껐으면 아무 일도 하지 않는다.

    돌려주는 값은 «실제로 켰는가»다. `doctor` 가 이것을 보여 준다 —
    켠 줄 알았는데 안 켜져 있는 상태를 화면에서 바로 구분하기 위해서다.
    """
    global _CONFIGURED
    if _CONFIGURED:
        return True

    props = env.sub("observability")
    if not props.get("enabled", False):
        return False

    endpoint = props.get("endpoint")
    if not endpoint:
        # 켜라고 했는데 보낼 곳이 없다. 콘솔로라도 내보내면 «켜져 있음»이 보인다.
        if not props.get("console", False):
            raise ObservabilityError(
                "observability.enabled 가 true 인데 endpoint 가 없다 — "
                "보낼 곳이 없으면 켠 것이 아니다. endpoint 를 주거나 console: true 로 둔다"
            )

    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
        from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
    except ImportError as exc:
        raise ObservabilityError(
            "관측을 켰는데 opentelemetry-sdk 가 없다 — `--extra otel` 로 설치한다. "
            "SDK 없이는 core 의 계측이 no-op 로 조용히 지나간다"
        ) from exc

    resource = Resource.create(
        {
            "service.name": str(props.get("service_name", env.get("app.name", "ardp"))),
            "service.version": str(env.get("app.release", "0")),
            "deployment.environment": env.profile,
            "ardp.engine_digest": str(env.get("app.engine_digest", "unset")),
            "ardp.customer": str(env.get("app.customer", "_default")),
        }
    )
    provider = TracerProvider(
        resource=resource,
        sampler=ParentBased(TraceIdRatioBased(float(props.get("sample_ratio", 1.0)))),
    )

    if endpoint:
        provider.add_span_processor(BatchSpanProcessor(_exporter(props, str(endpoint))))
    if props.get("console", False):
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter

        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _configure_logging(props)
    _CONFIGURED = True
    return True


def _exporter(props: dict[str, Any], endpoint: str):
    """프로토콜은 «설정»이다. 코드가 grpc/http 를 고르면 환경마다 코드가 갈린다."""
    protocol = str(props.get("protocol", "grpc"))
    if protocol not in PROTOCOLS:
        raise ObservabilityError(f"알 수 없는 프로토콜: {protocol} — 가능한 값: {PROTOCOLS}")

    try:
        if protocol == "grpc":
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

            return OTLPSpanExporter(endpoint=endpoint, insecure=bool(props.get("insecure", True)))

        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter as Http

        return Http(endpoint=endpoint)
    except ImportError as exc:
        raise ObservabilityError(
            f"{protocol} exporter 가 설치되지 않았다 — `--extra otel` 을 확인한다"
        ) from exc


def _configure_logging(props: dict[str, Any]) -> None:
    """표준 logging 을 켠다. **스팬과 로그가 같은 trace_id 를 달게 한다.**

    로그와 트레이스가 따로 놀면 「이 에러가 어느 실행의 것인가」를 시각으로 맞춰야 한다.
    포맷에 trace_id 를 넣어 두면 그 대조가 필요 없다.
    """
    level = str(props.get("log_level", "INFO")).upper()
    root = logging.getLogger("ardp")
    if root.handlers:
        return

    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)-5s %(name)s "
            "[trace_id=%(otelTraceID)s span_id=%(otelSpanID)s] %(message)s"
        )
    )
    root.addHandler(handler)
    root.setLevel(level)

    try:
        from opentelemetry.instrumentation.logging import LoggingInstrumentor

        LoggingInstrumentor().instrument(set_logging_format=False)
    except ImportError:
        # 계측 패키지가 없으면 포맷의 otelTraceID 가 비어 죽는다. 포맷을 낮춘다.
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-5s %(name)s %(message)s"))


def is_observability_configured() -> bool:
    return _CONFIGURED


def reset_for_tests() -> None:
    """테스트가 서로의 provider 를 물려받지 않게 한다. **테스트 전용.**"""
    global _CONFIGURED
    _CONFIGURED = False
