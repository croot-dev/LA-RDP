"""파이프라인 본체 — **워크플로우 엔진이 있든 없든 같은 코드가 돈다.**

`ardp-app-orchestrator` 의 자산은 이 함수들을 «감싸기만» 한다.
`ardp-app-cli` 도 같은 함수를 부른다. 그래서

  * 노트북:  `ardp-engine run`        (엔진 없이 동작)
  * 실서버:  워크플로우 자산 + 스케줄 + 리니지

가 같은 한 벌의 로직을 실행한다. 로직이 두 벌이 되는 순간 둘은 갈라진다.

── 이전 구조와 무엇이 다른가 ────────────────────────────────────────
단계가 `PipelineState` 를 손에서 손으로 넘기던 구조를 버렸다. 상태를 넘기면
단계를 «따로» 실행할 수 없고(= K8s Job 으로 쪼갤 수 없고), 계보가 메모리에만
있어서 사후에 복원되지 않는다.

지금은 단계마다 산출물을 아티팩트로 «내려놓고», 다음 단계는 `StepRequest.inputs`
로 그것을 «명시적으로» 받는다. 그래서 아홉 단계를 아홉 파드에 나눠도,
한 프로세스에서 이어 돌려도 결과와 계보가 같다.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from typing import Any

from ardp.core.contract.artifact import ArtifactRef
from ardp.core.contract.step import StepManifest, StepName, StepRequest
from ardp.core.observability import Attr, record_manifest, request_attributes, span
from ardp.core.pipeline.artifacts import ArtifactStore
from ardp.core.pipeline.steps import HANDLERS, STEP_INPUTS

__all__ = [
    "PipelineError",
    "RunResult",
    "STEP_INPUTS",
    "complete",
    "execute",
    "new_run_id",
    "plan_request",
    "run",
]


class PipelineError(RuntimeError):
    """단계 실행이 계약을 만족하지 못했다."""


def new_run_id() -> str:
    return f"run-{uuid.uuid4().hex[:16]}"


@dataclass
class RunResult:
    """1회 실행의 결과. **매니페스트의 나열이지 데이터가 아니다.**"""

    run_id: str
    partition: str | None = None
    manifests: list[StepManifest] = field(default_factory=list)

    @property
    def datapack_uri(self) -> str | None:
        for manifest in reversed(self.manifests):
            if manifest.step == StepName.PUBLISH.value and manifest.outputs:
                return manifest.outputs[0].uri
        return None

    def manifest_of(self, step: StepName | str) -> StepManifest | None:
        value = step.value if isinstance(step, StepName) else step
        return next((m for m in self.manifests if m.step == value), None)


def plan_request(
    ctx: Any,
    step: StepName | str,
    run_id: str,
    partition: str | None = None,
    *,
    known: dict[str, StepManifest] | None = None,
    parameters: dict[str, Any] | None = None,
) -> StepRequest:
    """**입력을 «찾는» 유일한 곳.** 단계 구현은 탐색하지 않는다.

    이미 아는 매니페스트(`known`)가 있으면 그것을 쓰고, 없으면 저장소에 남은
    매니페스트를 읽는다. 어느 쪽이든 결과는 «명시된 참조»이며, 단계 코드는
    자기 입력이 어디서 왔는지 묻지 않는다.
    """
    name = step if isinstance(step, StepName) else StepName.parse(step)
    known = known or {}
    store = ArtifactStore(ctx.get("object"))

    inputs: list[ArtifactRef] = []
    for producer, kind in STEP_INPUTS[name]:
        manifest = known.get(producer.value) or store.get_manifest(
            run_id, partition, producer.value
        )
        if manifest is None:
            raise PipelineError(
                f"{name.value}: 입력 {producer.value}/{kind} 의 매니페스트가 없다 — "
                f"{producer.value} 를 먼저 실행하거나 run_id 를 확인한다"
            )
        inputs.append(manifest.output_of(kind))

    return StepRequest(
        run_id=run_id,
        step=name.value,
        partition=partition,
        inputs=tuple(inputs),
        operation_version=str(ctx.env.get(f"pipeline.operations.{name.value}.version", "1")),
        parameters=parameters or {},
    )


def complete(ctx: Any, request: StepRequest) -> StepRequest:
    """요청에 «빠진 입력»을 이 실행의 확정된 매니페스트로 채운다.

    ── 이것이 «탐색»이 아닌 이유 ────────────────────────────────────
    이전 구조의 문제는 엔진이 저장소를 뒤져 «그럴듯한» 이전 결과를 찾은 것이었다.
    여기서 채우는 것은 `runs/<run_id>/<partition>/<step>/manifest.json` 하나 —
    (실행, 파티션, 단계) 에 대해 1:1 로 확정된 기록이다. 추측의 여지가 없다.

    필요한 이유는 오케스트레이터 쪽 사정이다. 자산 그래프의 간선은 «직전 단계»만
    잇는다. 관계분석이 청크와 의미를 둘 다 필요로 해도, 자산 입력으로는 직전 것만
    온다. 그것까지 자산으로 쪼개면 그래프가 아티팩트 종류만큼 부풀고, 오케스트레이터가
    파이프라인 내부 구조를 알게 된다 — 규칙 7이 막으려는 바로 그것이다.

    그래서 **오케스트레이터가 아는 것은 명시하고, 같은 실행 안에서 이미 확정된
    것은 매니페스트로 채운다.** 어느 쪽도 추정이 아니다.
    """
    name = StepName.parse(request.step)
    present = {ref.kind for ref in request.inputs}
    missing = [(p, k) for p, k in STEP_INPUTS[name] if k not in present]
    if not missing:
        return request

    store = ArtifactStore(ctx.get("object"))
    filled = list(request.inputs)
    for producer, kind in missing:
        manifest = store.get_manifest(request.run_id, request.partition, producer.value)
        if manifest is None:
            raise PipelineError(
                f"{name.value}: 입력 {producer.value}/{kind} 를 채울 수 없다 — "
                f"{producer.value} 가 이 실행({request.run_id})에서 돌지 않았다"
            )
        filled.append(manifest.output_of(kind))

    return replace(request, inputs=tuple(filled))


def execute(ctx: Any, request: StepRequest) -> StepManifest:
    """단계 «하나»를 실행한다. 러너 구현이 부르는 지점.

    스팬을 «여기»에 거는 이유: inprocess 든 K8s Job 이든 모든 실행이 이 함수를 지난다.
    단계 구현마다 계측을 넣으면 새 단계를 추가할 때 빠뜨리게 되고,
    빠진 계측은 «그 단계만 안 보이는» 형태로 나타나 원인을 찾기 어렵다.
    """
    name = StepName.parse(request.step)
    with span(f"ardp.step.{name.value}", **request_attributes(request)) as current:
        current.set_attribute(Attr.ENGINE_DIGEST, str(ctx.env.get("app.engine_digest", "unset")))
        manifest = HANDLERS[name](ctx, complete(ctx, request))
        record_manifest(current, manifest)
        return manifest


def run(
    ctx: Any,
    *,
    run_id: str | None = None,
    partition: str | None = None,
    steps: list[StepName | str] | None = None,
    parameters: dict[str, Any] | None = None,
) -> RunResult:
    """전체 1회 실행. **엔진 없이 이 함수만으로 완결된다.**"""
    result = RunResult(run_id=run_id or new_run_id(), partition=partition)
    selected = [
        s if isinstance(s, StepName) else StepName.parse(s)
        for s in (steps or list(StepName.sequence()))
    ]
    known: dict[str, StepManifest] = {}

    with span(
        "ardp.pipeline.run",
        **{
            Attr.RUN_ID: result.run_id,
            Attr.PARTITION: partition,
            Attr.ENGINE_DIGEST: str(ctx.env.get("app.engine_digest", "unset")),
        },
    ) as current:
        for name in selected:
            request = plan_request(
                ctx, name, result.run_id, partition, known=known, parameters=parameters
            )
            manifest = execute(ctx, request)
            known[name.value] = manifest
            result.manifests.append(manifest)

        current.set_attribute(Attr.RECORD_COUNT, sum(m.record_count for m in result.manifests))
        current.set_attribute(Attr.ARTIFACT_URI, result.datapack_uri or "")

    return result
