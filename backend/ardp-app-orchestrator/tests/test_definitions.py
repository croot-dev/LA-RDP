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


#: 꺼진 채 배포되면 «증상 없이» 손해가 쌓이는 것들. 청소가 여기 온다 (ADR 0007 §4).
CLEANUP_AUTOMATIONS = {"handoff_cleanup"}


def test_work_automations_default_to_stopped() -> None:
    """배포했다고 «업무»가 저절로 돌면 안 된다. 켜는 것은 운영의 결정이다.

    청소는 예외다 — `handoff_cleanup` 이 꺼진 채 배포되면 `handoff` 테이블이 런 수만큼
    자라고, 그 사실은 **디스크가 찰 때까지 아무 증상도 내지 않는다** (ADR 0007 §4).
    그래서 「전부 STOPPED」가 아니라 「업무는 STOPPED, 청소는 RUNNING」이 규칙이다.
    """
    running = {
        d.name
        for d in list(defs.sensors or []) + list(defs.schedules or [])
        if getattr(getattr(d, "default_status", None), "value", None) == "RUNNING"
    }
    assert not (running - CLEANUP_AUTOMATIONS), (
        f"업무인데 기본 상태가 RUNNING 인 자동화: {sorted(running - CLEANUP_AUTOMATIONS)}"
    )
    off = sorted(CLEANUP_AUTOMATIONS - running)
    assert not off, f"청소가 꺼진 채 배포된다 — 증상 없이 디스크가 찬다: {off}"


def test_io_manager_is_overridden_with_a_pointer_manager() -> None:
    """기본 `fs_io_manager` 는 파드가 갈리면 깨진다 — 로컬에서만 되고 운영에서 터진다.

    봉투는 `dagster` DB 에 둔다 (ADR 0007). 그래서 이 리소스는 `ardp` 를
    «의존하지 않는다» — 오케스트레이터는 오브젝트 스토리지를 아예 모른다.
    """
    from ardp.app.orchestrator.io_manager import PointerIOManager

    io_manager = defs.resources["io_manager"]
    assert isinstance(io_manager, PointerIOManager)
    assert not hasattr(io_manager, "object_store"), (
        "IOManager 가 오브젝트 스토리지를 들고 있다 — 봉투는 dagster DB 에 둔다 (ADR 0007)"
    )
