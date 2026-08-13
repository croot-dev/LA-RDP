"""오케스트레이터의 포트 — **«단계 하나를 누구에게 보낼 것인가».**

`ardp.core.ports` 는 파이프라인이 부르는 계약이다. 이것은 오케스트레이터가
부르는 계약이므로 여기 산다 — 포트는 «누가 필요로 하는가»의 자리다.

── `JobRunnerPort` 를 대체한다 ─────────────────────────────────────
예전에는 `inprocess`(같은 프로세스에서 엔진 호출)와 `k8s`(엔진 바이너리를 Job 으로)
둘을 감췄다. ADR 0004 로 실행 단위가 **컨테이너**가 되면서 두 구현이 모두 사라졌고,
남은 질문은 「어디서 돌릴까」가 아니라 **「누가 담당하는가」**가 됐다.

    collect  → DataConnector 컴포넌트 API
    parse …  → 외주 컨테이너

바뀐 것은 그 하나다. `ops.py` 는 여전히 `submit(StepRequest) -> StepManifest`
하나만 알고, 그래서 자산 코드는 담당이 누구인지 모른다.

── 오케스트레이터가 파이프라인을 여전히 모르는 이유 ────────────────
이 포트의 구현은 HTTP 클라이언트다. `ardp.core.pipeline` 을 import 하지 않으므로
컴파일되지 않은 오케스트레이터 이미지로 엔진 소스가 새지 않는다
(`test_09_orchestrator_thinness` 가 검사한다).
"""

from __future__ import annotations

from typing import Protocol

from ardp.core.contract import StepManifest, StepRequest


class StepDispatcherPort(Protocol):
    """단계 하나를 담당 컴포넌트에 보내고 결과를 받는다.

    `StepRequest` 를 그대로 넘기는 이유는 계보다. 요청에 입력 `ArtifactRef` 가
    명시돼 있으므로, 담당 컴포넌트는 저장소를 «탐색»하지 않는다. 탐색이 들어오면
    같은 파티션을 두 번 돌렸을 때 어느 산출물이 어느 실행의 것인지 말할 수 없다.
    """

    name: str

    def submit(self, request: StepRequest) -> StepManifest: ...


class StepNotDispatchable(RuntimeError):
    """이 단계를 담당할 컴포넌트가 아직 없다.

    **조용히 빈 결과를 돌려주지 않는다.** 그렇게 하면 자산이 «성공한 채로»
    아무것도 하지 않고 끝나고, 그 사실은 산출물이 빈 것을 누가 볼 때까지 드러나지 않는다.
    """


__all__ = ["StepDispatcherPort", "StepNotDispatchable"]
