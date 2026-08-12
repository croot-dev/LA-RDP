"""계측 스모크 — **「계측을 넣었다」와 「스팬이 나온다」는 다른 문장이다.**

단위 테스트는 `span()` 이 스팬을 낸다는 것을 본다. 이 스크립트는 그보다 뒤를 본다 —
실제 `bootstrap()` 을 거쳐 실제 파이프라인을 돌렸을 때 트레이스가 «이어지는가».

계측은 조용히 끊긴다. 스팬을 내는 코드는 그대로인데 provider 설정이 어긋나거나
컨텍스트가 전파되지 않으면, 예외 없이 «비어 있는 대시보드»만 남는다.
CI 가 그것을 잡지 않으면 사고가 난 뒤에 안다.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

EXPECTED_ROOT = "ardp.pipeline.run"
EXPECTED_STEPS = {"collect", "parse", "chunk", "embed", "govern", "package", "publish"}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    memory = InMemorySpanExporter()
    provider = TracerProvider(resource=Resource.create({"service.name": "ardp-smoke"}))
    provider.add_span_processor(SimpleSpanProcessor(memory))
    trace.set_tracer_provider(provider)

    import os

    workspace = Path(tempfile.mkdtemp())
    os.environ.update(
        {
            "ARDP_PROFILE": "local",
            "ARDP_STORES__OBJECT__ROOT": str(workspace / "objects"),
            "ARDP_STORES__RELATIONAL__PATH": str(workspace / "ardp.sqlite3"),
            "ARDP_STORES__VECTOR__PATH": str(workspace / "vector.sqlite3"),
            "ARDP_STORES__GRAPH__PATH": str(workspace / "graph.sqlite3"),
        }
    )

    from ardp.autoconfigure import bootstrap
    from ardp.core.observability import Attr
    from ardp.core.pipeline import run

    result = run(bootstrap(), partition="2026-08-01|handbook")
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
