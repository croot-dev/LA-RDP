"""플랫폼 — Governance Manager · Data Packager."""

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
