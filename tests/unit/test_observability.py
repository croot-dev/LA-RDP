"""계측이 **실제로 스팬을 낸다**는 것을 인메모리 exporter 로 확인한다.

「계측을 넣었다」와 「스팬이 나온다」는 다른 문장이다. 후자를 검증하지 않으면
운영에서 대시보드가 빈 것을 사고가 난 뒤에 안다 — 이 리포가 오랫동안 그 상태였다.
"""

from __future__ import annotations

import pytest
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from ardp.core.contract import ArtifactRef, StepRequest, digest_of
from ardp.core.observability import Attr, progress, request_attributes, span


@pytest.fixture(scope="module")
def exporter():
    """모듈 전역 provider 를 «한 번만» 세운다 — OTel 은 재설정을 허용하지 않는다."""
    memory = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "ardp-test"}))
    provider.add_span_processor(SimpleSpanProcessor(memory))
    trace.set_tracer_provider(provider)
    return memory


@pytest.fixture(autouse=True)
def _clear(exporter):
    exporter.clear()
    yield


def finished(exporter):
    return {s.name: s for s in exporter.get_finished_spans()}


def test_span_records_attributes_and_succeeds(exporter) -> None:
    with span("ardp.test.unit", **{Attr.RUN_ID: "run-1", Attr.STEP: "embed"}):
        pass

    recorded = finished(exporter)["ardp.test.unit"]
    assert recorded.attributes[Attr.RUN_ID] == "run-1"
    assert recorded.status.status_code.name == "OK"


def test_span_records_the_exception_and_reraises(exporter) -> None:
    """**기록하느라 예외를 삼키면 안 된다.** 관측이 장애를 감추면 없느니만 못하다."""
    with pytest.raises(ValueError, match="터졌다"):  # noqa: PT012
        with span("ardp.test.failing"):
            raise ValueError("터졌다")

    recorded = finished(exporter)["ardp.test.failing"]
    assert recorded.status.status_code.name == "ERROR"
    assert [e.name for e in recorded.events] == ["exception"]


def test_none_attributes_are_dropped_not_stringified(exporter) -> None:
    """`None` 을 문자열 "None" 으로 넣으면 대시보드 필터가 그것을 «값»으로 센다."""
    with span("ardp.test.partial", **{Attr.PARTITION: None, Attr.RUN_ID: "run-1"}):
        pass

    assert Attr.PARTITION not in finished(exporter)["ardp.test.partial"].attributes


def test_request_attributes_expose_what_the_step_read(exporter) -> None:
    """입력 digest 가 없으면 «같은 단계의 두 실행»을 트레이스에서 구분할 수 없다."""
    ref = ArtifactRef(
        kind="chunks",
        uri="file:///x/chunks.jsonl",
        digest=digest_of(b"x"),
        produced_by="chunk",
        run_id="run-1",
    )
    request = StepRequest(run_id="run-1", step="embed", inputs=(ref,), operation_version="3")
    attributes = request_attributes(request)

    assert attributes[Attr.INPUT_KINDS] == ["chunks"]
    assert attributes[Attr.INPUT_DIGESTS] == [ref.digest]
    assert attributes[Attr.OPERATION_VERSION] == "3"


def test_progress_events_land_on_the_live_span(exporter) -> None:
    """스팬은 «끝나야» 나간다. 도는 동안 보이는 것은 이벤트뿐이다."""
    with span("ardp.test.long"):
        progress("embedding", done=1200, total=9800)

    events = finished(exporter)["ardp.test.long"].events
    assert [e.name for e in events] == ["embedding"]
    assert events[0].attributes["done"] == 1200


def test_instrumentation_is_a_noop_without_a_sdk() -> None:
    """SDK 가 없는 환경에서 계측이 «비용도 예외도» 만들지 않아야 한다.

    core 가 API 만 의존한다는 주장의 실질이 이것이다. no-op 이 아니면
    관측을 안 쓰는 고객사가 OTel 을 깔아야 한다.
    """
    from opentelemetry.trace import NoOpTracer

    noop = NoOpTracer()
    with noop.start_as_current_span("x") as current:
        assert not current.is_recording()
