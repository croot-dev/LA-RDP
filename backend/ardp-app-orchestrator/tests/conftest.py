"""오케스트레이터 테스트 — **워크플로우 엔진 없이도, 컴포넌트 없이도 돈다.**

자산이 얇다는 것은 «가짜 디스패처 하나면 전부 검증된다»는 뜻이기도 하다.
여기서 실제 DB·모델·컴포넌트가 필요해진다면 자산이 두꺼워진 것이다.

── 무엇이 바뀌었나 ──────────────────────────────────────────────────
예전에는 `FakeRunner` 가 `JobRunnerPort` 를 흉내 냈다 — `status()` · `manifest()` ·
`last_report()` · `pending_partitions()` 까지. ADR 0004 로 그 포트가 사라지고
ADR 0005 가 `StepDispatcherPort` 로 대체하면서 **계약이 `submit` 하나로 줄었다.**
가짜도 같이 줄어야 한다. 실물에 없는 메서드를 가짜가 갖고 있으면 그 가짜를 쓰는
테스트는 «없는 기능»을 검증하게 된다.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest
from ardp.core.contract import ArtifactRef, StepManifest, StepRequest, digest_of

#: 단계 → 그 단계가 내놓는 아티팩트 종류. 가짜도 «진짜와 같은 모양»을 내야
#: 입력 배선(어떤 참조가 다음 단계로 넘어가는가)을 검증할 수 있다.
OUTPUT_KIND = {
    "collect": "documents",
    "parse": "parsed",
    "chunk": "chunks",
    "embed": "embeddings",
    "analyze_semantics": "semantics",
    "analyze_relations": "relations",
    "govern": "decisions",
    "package": "datapack",
    "publish": "datapack",
}


@dataclass
class FakeDispatcher:
    """`StepDispatcherPort` 의 가짜 구현 — 계약은 `submit` 하나뿐이다.

    «무엇이 어떤 순서로, 어떤 입력을 달고 요청됐는지»를 기록한다.
    입력을 기록하는 것이 핵심이다 — 자산 그래프의 간선과 실제 데이터 의존이
    같은지는 그것으로만 확인된다.
    """

    requests: list[StepRequest] = field(default_factory=list)

    name = "fake"

    @property
    def calls(self) -> list[tuple[str, str | None]]:
        return [(r.step, r.partition) for r in self.requests]

    def submit(self, request: StepRequest) -> StepManifest:
        self.requests.append(request)
        kind = OUTPUT_KIND[request.step]
        ref = ArtifactRef(
            kind=kind,
            uri=f"file:///fake/{request.run_id}/{request.step}/{kind}.jsonl",
            digest=digest_of(f"{request.run_id}:{request.step}".encode()),
            record_count=10,
            produced_by=request.step,
            run_id=request.run_id,
            partition=request.partition,
            produced_at="2026-08-01T00:00:00+00:00",
        )
        return StepManifest(
            external_id=f"{request.run_id}:{request.step}",
            run_id=request.run_id,
            step=request.step,
            partition=request.partition,
            outputs=(ref,),
        )


class StubResource:
    """`ArdpResource` 의 자리. **실물과 같은 표면만 갖는다** — 셋뿐이다."""

    def __init__(self, dispatcher: FakeDispatcher) -> None:
        self.dispatcher = dispatcher

    def submit(self, request: StepRequest) -> StepManifest:
        return self.dispatcher.submit(request)

    def list_sources(self) -> list[str]:
        return ["handbook", "reports"]

    def operation_version(self, step: str) -> str:
        return "1"


@pytest.fixture
def dispatcher() -> FakeDispatcher:
    return FakeDispatcher()


@pytest.fixture
def ardp(dispatcher: FakeDispatcher) -> StubResource:
    return StubResource(dispatcher)
