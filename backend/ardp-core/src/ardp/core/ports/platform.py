"""플랫폼 — Governance Manager · Data Packager · Pod Orchestrator."""

from __future__ import annotations

from typing import Any, Protocol


class GovernancePort(Protocol):
    """정책 번들을 읽고 항목마다 «판정 + 근거»를 낸다.

    판정만 돌려주면 DataPack 의 governance 구획을 채울 수 없다.
    「왜 이렇게 됐어?」에 답하려면 근거가 판정과 같이 나와야 한다.
    """

    name: str
    policy_version: str

    def load_bundle(self) -> Any: ...
    def decide(self, item: Any) -> Any: ...


class PackagerPort(Protocol):
    """AIReadyDataPack 을 만든다.

    `pack` 은 데이터만이 아니라 provenance · lineage · execution · governance 를
    «같이» 봉인한다. 나중에 붙이는 계보는 계보가 아니다.
    """

    name: str

    def pack(self, request: Any) -> Any: ...
    def publish(self, pack: Any) -> str: ...


# ── `JobRunnerPort` 가 있던 자리 ─────────────────────────────────────
# 「단계를 어디서 돌릴 것인가」를 감추던 포트였다 — `inprocess`(같은 프로세스에서
# 엔진 호출)와 `k8s`(엔진 바이너리를 Job 으로) 둘을 같은 계약 뒤에 뒀다.
#
# ADR 0004 로 실행 단위가 **컨테이너**가 되면서 그 질문 자체가 사라졌다. 남은 질문은
# 「누가 담당하는가」이고, 그것은 파이프라인이 아니라 **오케스트레이터**가 묻는다.
# 그래서 계약도 core 가 아니라 그쪽에 있다 — `ardp.app.orchestrator.ports`.
#
# 포트는 «누가 필요로 하는가»의 자리다. 아무도 부르지 않는 계약을 core 에 남겨 두면
# 「구현이 어딘가 있겠지」로 읽히고, 실제로는 없다.
