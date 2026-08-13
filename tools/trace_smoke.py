"""계측 스모크 — **「계측을 넣었다」와 「스팬이 나온다」는 다른 문장이다.**

단위 테스트는 `span()` 이 스팬을 낸다는 것을 본다. 이 스크립트는 그보다 뒤를 본다 —
실제로 조립된 컨텍스트로 파이프라인을 돌렸을 때 트레이스가 «이어지는가».

계측은 조용히 끊긴다. 스팬을 내는 코드는 그대로인데 provider 설정이 어긋나거나
컨텍스트가 전파되지 않으면, 예외 없이 «비어 있는 대시보드»만 남는다.
CI 가 그것을 잡지 않으면 사고가 난 뒤에 안다.

── 지금 돌지 않는 이유 ─────────────────────────────────────────────
ADR 0004 로 `ardp.autoconfigure.bootstrap()` 이 사라졌고, 루트 `.env` 를 읽어
조립하는 새 경로는 아직 없다. 검사할 파이프라인이 없으므로 «통과»를 찍지 않는다 —
계측 스모크가 조용히 성공하는 것은 계측이 끊긴 것과 구분되지 않는다.
"""

from __future__ import annotations

import sys

EXPECTED_ROOT = "ardp.pipeline.run"
EXPECTED_STEPS = {"collect", "parse", "chunk", "embed", "govern", "package", "publish"}


NOT_ASSEMBLED = (
    "ARDP 컨텍스트가 조립되지 않았다 — ADR 0004 의 «남은 것»이다.\n"
    "  · 사라진 것: ardp.autoconfigure.bootstrap() · ARDP_PROFILE · config/application.yaml\n"
    "  · 필요한 것: 루트 `.env` 를 pydantic-settings 로 읽는 조립 경로\n"
    "그것이 생기면 아래 검사를 그대로 되살린다."
)


def assemble():
    """실행할 컨텍스트를 만든다. **조립 경로가 생기면 여기만 바뀐다.**"""
    raise RuntimeError(NOT_ASSEMBLED)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    try:
        context = assemble()
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 2

    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    memory = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "ardp-smoke"}))
    provider.add_span_processor(SimpleSpanProcessor(memory))
    trace.set_tracer_provider(provider)

    from ardp.core.observability import Attr
    from ardp.core.pipeline import run

    result = run(context, partition="2026-08-01|handbook")
    spans = memory.get_finished_spans()

    names = {s.name for s in spans}
    missing = {f"ardp.step.{s}" for s in EXPECTED_STEPS} - names
    if EXPECTED_ROOT not in names or missing:
        print(
            f"계측이 끊겼다 — 없는 스팬: {sorted(missing | ({EXPECTED_ROOT} - names))}",
            file=sys.stderr,
        )
        return 1

    traces = {s.context.trace_id for s in spans}
    if len(traces) != 1:
        print(
            f"스팬이 {len(traces)}개 트레이스로 흩어졌다 — 컨텍스트가 전파되지 않는다",
            file=sys.stderr,
        )
        return 1

    step = next(s for s in spans if s.name == "ardp.step.embed")
    for required in (Attr.RUN_ID, Attr.INPUT_DIGESTS, Attr.ARTIFACT_DIGEST, Attr.ENGINE_DIGEST):
        if required not in step.attributes:
            print(f"스팬에 계보 속성이 없다: {required}", file=sys.stderr)
            return 1

    print(f"ok: {len(spans)} spans, 1 trace, run_id={result.run_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
