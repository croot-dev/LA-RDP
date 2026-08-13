"""Dagster Resource — 자산이 컴포넌트에 닿는 «유일한» 통로.

자산 함수 안에서 클라이언트를 만들지 않는다. 여기서 주입받는다.

이 리소스가 실행에 쓰는 것은 **`StepDispatcherPort` 하나뿐이다.**
저장소·모델·추출기를 여기서 꺼내 «파이프라인 일에» 쓰기 시작하면 오케스트레이터
이미지가 엔진의 일을 하게 되고, 컴파일 경계가 무너진다.

── 무엇이 바뀌었나 (ADR 0004 + 규칙 3 채우기) ──────────────────────
예전에는 `ardp.autoconfigure.bootstrap()` 으로 컨텍스트를 통째로 조립하고
그 안에서 `JobRunnerPort` 를 꺼냈다. 조건부 조립도 러너 모듈도 사라졌으므로,
지금 남는 것은 «담당 컴포넌트에 HTTP 로 보내는» 디스패처 하나다.

리소스가 얇아진 만큼 자산·op 는 **한 줄도 바뀌지 않았다** — 그것이 포트를 둔 값이다.
"""

from __future__ import annotations

import dagster as dg
from ardp.app.orchestrator.dispatcher import ComponentQuery, HttpStepDispatcher
from ardp.core.contract import StepManifest, StepRequest


class ArdpResource(dg.ConfigurableResource):
    """디스패처를 프로세스당 한 번 만든다. 자산마다 다시 만들지 않는다."""

    _dispatcher = None

    def setup_for_execution(self, context: dg.InitResourceContext) -> None:
        self._dispatcher = HttpStepDispatcher()

    @property
    def dispatcher(self) -> HttpStepDispatcher:
        if self._dispatcher is None:
            self._dispatcher = HttpStepDispatcher()
        return self._dispatcher

    def submit(self, request: StepRequest) -> StepManifest:
        """op 가 부르는 유일한 메서드. 담당이 누구인지는 디스패처가 안다."""
        return self.dispatcher.submit(request)

    def list_sources(self) -> list[str]:
        """센서가 파티션을 등록할 때 묻는다. **오케스트레이터는 탐색하지 않는다.**

        원천 목록은 코드에 없다 — 고객이 등록하고 «확정한» 것이 원천이다.
        그래서 담당 컴포넌트에 묻는다.
        """
        return ComponentQuery().applied_specs()

    def operation_version(self, step: str) -> str:
        """연산 버전은 «설정»이다. op 안에 상수로 박으면 산출물과 어긋난다.

        ADR 0004 로 단계별 버전을 담던 설정 계층이 사라졌다. 담당 컴포넌트가
        자기 응답에 `operation_version` 을 실어 주는 것이 옳으므로, 여기서는
        «묻지 않았다»는 뜻의 기본값만 준다.
        """
        return "1"
