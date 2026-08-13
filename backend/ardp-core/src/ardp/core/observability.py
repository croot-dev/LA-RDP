"""관측 — **OpenTelemetry API 위에 사설 추상화를 얹지 않는다.**

`registry.yaml` 의 non_ports 에 `TelemetryPort` 가 «포트가 아닌 이유»와 함께 적혀 있다.

    OpenTelemetry API가 이미 벤더 중립 계약이다. 표준 위에 사설 추상화를 얹으면
    교체 가능성은 늘지 않고 결합만 는다.

그래서 이 모듈은 포트가 아니라 **얇은 관용구 모음**이다. 하는 일은 셋뿐이다.

    · 속성 이름을 한곳에서 정한다      (`ardp.run_id` 를 세 곳에서 다르게 쓰지 않도록)
    · 예외를 기록하고 다시 던진다      (기록하느라 예외를 삼키는 사고를 막는다)
    · 계약 객체를 속성으로 «펼친다»     (StepRequest → run_id·step·partition·입력 digest)

── `ardp-core` 가 OTel 을 직접 import 해도 되는 이유 ────────────────
`opentelemetry-api` 는 «인프라»가 아니라 «계약»이다. SDK 도 exporter 도 없으면
API 는 **아무 일도 하지 않는 no-op 구현**을 돌려준다. 설정하지 않은 환경에서
비용이 0이고, 조립도 필요 없다. test_01 의 금지 목록에 OTel 이 없는 것은 그 때문이다.

**SDK 는 다르다.** `opentelemetry.sdk` 는 exporter·샘플러·리소스를 아는 인프라이며,
그것을 고르는 곳은 설정을 읽는 곳 — 즉 `.env` 를 읽는 API door(`ardp-app-api`) —
뿐이어야 한다. core 가 SDK 를 import 하면 규칙 2가 깨진다.
`test_11_observability` 가 막는다.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, SpanKind, StatusCode

#: 계측 라이브러리의 이름. 스팬의 출처를 «어느 코드가 냈는가»로 구분한다.
INSTRUMENTATION = "ardp.core"

tracer = trace.get_tracer(INSTRUMENTATION)


class Attr:
    """속성 이름의 단일 진실.

    같은 개념을 `ardp.run_id` · `run_id` · `runId` 로 흩어 쓰면 대시보드에서
    필터가 안 걸린다. 그런 어긋남은 사고가 난 «뒤에» 발견된다.
    """

    RUN_ID = "ardp.run_id"
    STEP = "ardp.step"
    PARTITION = "ardp.partition"
    OPERATION_ID = "ardp.operation_id"
    OPERATION_VERSION = "ardp.operation_version"
    ENGINE_DIGEST = "ardp.engine_digest"
    MODEL_VERSION = "ardp.model_version"
    PROMPT_VERSION = "ardp.prompt_version"

    ARTIFACT_KIND = "ardp.artifact.kind"
    ARTIFACT_URI = "ardp.artifact.uri"
    ARTIFACT_DIGEST = "ardp.artifact.digest"
    ARTIFACT_BYTES = "ardp.artifact.bytes"
    RECORD_COUNT = "ardp.record_count"

    INPUT_KINDS = "ardp.input.kinds"
    INPUT_DIGESTS = "ardp.input.digests"

    COMPONENT = "ardp.component"
    BINDING = "ardp.binding"
    CLASSIFICATION = "ardp.classification"
    POLICY_VERSION = "ardp.policy_version"
    EMBEDDING_DIMENSION = "ardp.embedding.dimension"


def _clean(attributes: dict[str, Any]) -> dict[str, Any]:
    """None 은 속성으로 넣지 않는다 — 백엔드마다 «없음»의 표현이 다르다."""
    return {k: v for k, v in attributes.items() if v is not None}


@contextmanager
def span(name: str, kind: SpanKind = SpanKind.INTERNAL, **attributes: Any) -> Iterator[Span]:
    """스팬 하나. **예외는 기록하고 «다시 던진다».**

    관측 코드가 예외를 삼키면 실패가 조용해진다. 관측을 넣어서 장애를 늦게 아는 것은
    관측이 없는 것보다 나쁘다.

    SDK 의 자동 기록을 «끄고» 직접 기록한다. 켜 두면 같은 예외가 두 번 붙는다 —
    SDK 가 한 번, 여기서 한 번. 트레이스에 exception 이벤트가 둘씩 쌓이면
    「재시도가 있었나」로 잘못 읽힌다.
    """
    with tracer.start_as_current_span(
        name,
        kind=kind,
        attributes=_clean(attributes),
        record_exception=False,
        set_status_on_exception=False,
    ) as current:
        try:
            yield current
        except Exception as exc:
            current.record_exception(exc)
            current.set_status(StatusCode.ERROR, str(exc))
            raise
        else:
            current.set_status(StatusCode.OK)


def request_attributes(request: Any) -> dict[str, Any]:
    """`StepRequest` 를 속성으로 펼친다.

    입력 digest 를 넣는 이유: 같은 단계가 두 번 돌았을 때 «무엇을 읽고 돌았는지»가
    다르면 그것은 다른 실행이다. 트레이스만 보고 그 구분이 되어야 한다.
    """
    return {
        Attr.RUN_ID: request.run_id,
        Attr.STEP: request.step,
        Attr.PARTITION: request.partition,
        Attr.OPERATION_VERSION: request.operation_version,
        Attr.INPUT_KINDS: [ref.kind for ref in request.inputs],
        Attr.INPUT_DIGESTS: [ref.digest for ref in request.inputs],
    }


def record_manifest(current: Span, manifest: Any) -> None:
    """단계가 «무엇을 냈는지»를 스팬에 남긴다."""
    operation = manifest.operation
    current.set_attributes(
        _clean(
            {
                Attr.RECORD_COUNT: manifest.record_count,
                Attr.ARTIFACT_URI: manifest.artifact_uri,
                Attr.ARTIFACT_DIGEST: [ref.digest for ref in manifest.outputs],
                Attr.OPERATION_ID: operation.operation_id if operation else None,
                Attr.MODEL_VERSION: operation.model_version if operation else None,
                Attr.PROMPT_VERSION: operation.prompt_version if operation else None,
            }
        )
    )


def progress(name: str, **attributes: Any) -> None:
    """진행 중 이벤트. **런이 도는 동안 보이는 유일한 것.**

    스팬은 끝나야 내보내진다. 10분짜리 임베딩이 도는 동안 아무것도 안 보이면
    「멈춘 건가 도는 건가」를 알 수 없다. 이벤트는 스팬이 살아 있는 동안 붙는다.
    """
    current = trace.get_current_span()
    if current.is_recording():
        current.add_event(name, attributes=_clean(attributes))


__all__ = [
    "INSTRUMENTATION",
    "Attr",
    "Span",
    "SpanKind",
    "progress",
    "record_manifest",
    "request_attributes",
    "span",
    "tracer",
]
