"""플랫폼 — Governance Manager · Data Packager · Pod Orchestrator."""

from __future__ import annotations

from typing import Any, Protocol

from ardp.core.contract.step import StepManifest, StepRequest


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


class JobRunnerPort(Protocol):
    """실행 배치 + 상태·계보 조회.

    `inprocess` 와 `k8s` 가 «같은 계약»을 만족한다.

        inprocess  같은 프로세스에서 엔진 코드를 호출     (로컬 개발)
        k8s        ardp-engine 바이너리를 Job 으로 띄움   (개발서버 · 운영)

    호출하는 쪽은 어느 쪽인지 모른다. 그래서 자산 코드가 환경에 따라 달라지지 않는다.

    ── submit 이 StepRequest 를 받는 이유 ────────────────────────────
    이전 시그니처는 `submit(step, run_id, partition)` 이었다. 엔진이 저장소를 뒤져
    이전 단계 산출물을 «찾아야» 했고, 그러면 데이터 의존이 암묵적이 된다.
    같은 파티션을 두 번 돌렸을 때 어느 산출물이 어느 실행의 것인지 말할 수 없고,
    계보는 사후 추정이 된다. `StepRequest.inputs` 가 그 추정을 없앤다.
    """

    name: str

    def submit(self, request: StepRequest) -> StepManifest: ...
    def status(self, external_id: str) -> Any: ...
    def manifest(self, run_id: str, step: str) -> StepManifest | None: ...

    #: 자산 체크용 리포트. 판정 자료이지 데이터 계약이 아니다.
    def last_report(self) -> dict[str, Any]: ...

    # 센서용 조회. 오케스트레이터는 «묻기»만 하고 스스로 탐색하지 않는다.
    def list_sources(self) -> list[str]: ...
    def pending_partitions(self, since: str) -> list[tuple[str, str]]: ...
