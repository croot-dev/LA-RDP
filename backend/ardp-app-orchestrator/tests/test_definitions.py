"""정의가 «로드되는가». 배포 전에 잡히는 가장 값싼 오류다.

코드 로케이션이 로드되지 않으면 UI 가 통째로 비어 있고,
그 사실을 배포 후에야 알게 된다.
"""

from __future__ import annotations

import pytest

pytest.importorskip("dagster")

from ardp.app.orchestrator.definitions import defs  # noqa: E402


def specs():
    return list(defs.resolve_all_asset_specs())


def test_definitions_load() -> None:
    assert specs()


def test_every_asset_is_partitioned() -> None:
    """파티션 없는 자산은 매번 전량 재처리된다 — 문서가 늘면 감당이 안 된다."""
    unpartitioned = [s.key.to_user_string() for s in specs() if s.partitions_def is None]
    assert not unpartitioned, f"파티션이 없는 자산: {unpartitioned}"


def test_every_asset_declares_owner_and_code_version() -> None:
    """리니지를 제품 가치로 내세운다면 소유자와 «코드 버전»은 비어 있으면 안 된다.

    이전 판은 이름만 code_version 이고 실제로는 owners 만 봤다.
    코드 버전이 없으면 「어떤 버전이 이 자산을 만들었나」에 답할 수 없다.
    """
    missing = [s.key.to_user_string() for s in specs() if not s.owners or not s.code_version]
    assert not missing, f"소유자 또는 코드 버전이 없는 자산: {missing}"


def test_sensors_and_schedules_default_to_stopped() -> None:
    """배포했다고 배치가 저절로 돌면 안 된다. 켜는 것은 운영의 결정이다."""
    running = [
        d.name
        for d in list(defs.sensors or []) + list(defs.schedules or [])
        if getattr(getattr(d, "default_status", None), "value", None) == "RUNNING"
    ]
    assert not running, f"기본 상태가 RUNNING 인 자동화: {running}"


def test_io_manager_is_overridden_with_a_pointer_manager() -> None:
    """기본 IOManager 는 파드가 갈리면 깨진다. 그리고 ardp 리소스가 «주입»되어야 한다."""
    from ardp.app.orchestrator.io_manager import PointerIOManager

    io_manager = defs.resources["io_manager"]
    assert isinstance(io_manager, PointerIOManager)
    assert io_manager.ardp is not None, "ardp 리소스가 IOManager 에 연결되지 않았다"
