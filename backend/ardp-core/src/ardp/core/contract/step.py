"""단계 계약 — **단계 이름의 단일 진실이 여기 있다.**

이전에는 단계 이름이 네 곳에 흩어져 있었다.

    ops.py          "parse" · "chunk" · "embed" …
    core.pipeline   step_collect · step_extract …
    cli             --step 뒤에 오는 문자열
    러너 구현        submit(step=...) 의 문자열

문자열이 서로 어긋나도 아무도 실패하지 않았다. 실행해야 알 수 있었다.
`StepName` 을 열거형으로 두고 나머지 전부가 이것을 참조하면, 어긋남은
import 시점이나 테스트에서 잡힌다.

`StepRequest` 는 **의존을 명시적으로 만든다.** 이전의 `submit(step, run_id, partition)` 은
엔진이 저장소를 뒤져 이전 결과를 «찾게» 했다. 그러면 계보가 사후 추정이 되고,
같은 파티션을 두 번 돌리면 어느 산출물이 어느 실행의 것인지 말할 수 없다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from ardp.core.contract.artifact import ArtifactRef


class StepName(StrEnum):
    """파이프라인 단계의 «전부». 여기 없는 단계는 존재하지 않는다.

    순서는 선언 순서다 — `StepName.sequence()` 가 기본 실행 순서를 준다.
    """

    COLLECT = "collect"
    PARSE = "parse"
    CHUNK = "chunk"
    EMBED = "embed"
    ANALYZE_SEMANTICS = "analyze_semantics"
    ANALYZE_RELATIONS = "analyze_relations"
    GOVERN = "govern"
    PACKAGE = "package"
    PUBLISH = "publish"

    @classmethod
    def sequence(cls) -> tuple[StepName, ...]:
        return tuple(cls)

    @classmethod
    def parse(cls, raw: str) -> StepName:
        try:
            return cls(raw)
        except ValueError as exc:
            known = ", ".join(s.value for s in cls)
            raise ValueError(f"알 수 없는 단계: {raw!r} — 가능한 값: {known}") from exc


class StepStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class StepRequest:
    """«무엇을 실행하라»는 요청. 오케스트레이터가 만들고 엔진이 받는다.

    `inputs` 가 이 계약의 핵심이다. 엔진은 저장소를 «탐색»하지 않고
    여기 적힌 산출물만 읽는다. 그래서 같은 요청은 언제나 같은 것을 읽는다.
    """

    run_id: str
    step: str
    partition: str | None = None
    inputs: tuple[ArtifactRef, ...] = ()
    operation_version: str = "0"
    parameters: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        StepName.parse(self.step)  # 이름이 계약에 없으면 여기서 죽는다
        if not self.run_id:
            raise ValueError("run_id 없는 요청은 계보에 연결되지 않는다")

    def input_of(self, kind: str) -> ArtifactRef:
        for ref in self.inputs:
            if ref.kind == kind:
                return ref
        available = [i.kind for i in self.inputs]
        raise KeyError(f"{self.step}: 입력에 {kind} 가 없다 (있는 것: {available})")


@dataclass(frozen=True)
class OperationManifest:
    """**이 산출물이 어떻게 만들어졌는가.** 재현성의 최소 단위.

    「어떤 버전의 코드가」 `engine_digest` · `operation_version`
    「어떤 모델이」      `model_version` · `prompt_version`
    「어떤 설정으로」    `parameters`
    「무엇을 읽어」      `inputs`
    「무엇을 냈는가」    `outputs`
    """

    operation_id: str
    step: str
    operation_version: str
    engine_digest: str
    started_at: str
    ended_at: str
    inputs: tuple[ArtifactRef, ...] = ()
    outputs: tuple[ArtifactRef, ...] = ()
    parameters: dict[str, object] = field(default_factory=dict)
    model_version: str | None = None
    prompt_version: str | None = None


@dataclass(frozen=True)
class StepManifest:
    """한 단계의 실행 결과. **오케스트레이터가 보는 전부이자 봉투에 실리는 것.**

    산출물 자체가 아니라 «어디에 있는지 + 어떻게 만들어졌는지»를 돌려준다.
    자산이 데이터를 손에 쥐면 오케스트레이터 이미지가 엔진의 일을 하게 된다.
    """

    external_id: str
    run_id: str
    step: str
    status: str = StepStatus.SUCCEEDED.value
    partition: str | None = None
    outputs: tuple[ArtifactRef, ...] = ()
    operation: OperationManifest | None = None
    message: str = ""

    @property
    def record_count(self) -> int:
        return sum(o.record_count for o in self.outputs)

    @property
    def artifact_uri(self) -> str | None:
        return self.outputs[0].uri if self.outputs else None

    def output_of(self, kind: str) -> ArtifactRef:
        for ref in self.outputs:
            if ref.kind == kind:
                return ref
        raise KeyError(f"{self.step}: 산출물에 {kind} 가 없다")
