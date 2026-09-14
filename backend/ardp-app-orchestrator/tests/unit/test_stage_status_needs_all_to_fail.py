"""단계 상태 — 한 건 실패는 단계 실패가 아니다.

6만 건 중 한 건이 실패해도 나머지는 계속 가고 다음 단계도 그것을 받는다. 그때
「실패」라고 쓰면 도는 중인 단계가 멈춘 것으로 읽힌다. 끝난 뒤에도 성공이 0 일 때만
실패이고, 실패 «건수»는 `counts.failed` 가 따로 답한다.

SQL 쪽 같은 판단은 `adapters/transitions.py` 의 `staged` CTE 에 있다. 둘이 갈리면
목록과 상세가 같은 단계를 다르게 쓴다.
"""

from __future__ import annotations

from ardp_app_orchestrator.api import PENDING, _stage_status


def _counts(**kwargs: int) -> dict[str, int]:
    return kwargs


def test_no_run_is_pending() -> None:
    assert _stage_status({}, 0) == PENDING


def test_one_failure_while_others_run_is_not_failed() -> None:
    """이번 정책의 핵심 — 실패 1건이 있어도 도는 중이면 진행 중이다."""
    status = _stage_status(_counts(COMPLETED=10, FAILED=1, RUNNING=5), total=16)

    assert status == "RUNNING"


def test_one_failure_with_the_rest_complete_is_done() -> None:
    status = _stage_status(_counts(COMPLETED=15, FAILED=1), total=16)

    assert status == "COMPLETED"


def test_everything_failed_is_failed() -> None:
    status = _stage_status(_counts(FAILED=16), total=16)

    assert status == "FAILED"


def test_failed_and_aborted_with_no_success_is_failed() -> None:
    """중단도 끝난 것이다. 성공이 0 이면 그 단계는 아무것도 못 만들었다."""
    status = _stage_status(_counts(FAILED=10, ABORTED=6), total=16)

    assert status == "FAILED"


def test_only_registered_is_registered() -> None:
    assert _stage_status(_counts(REGISTERED=16), total=16) == "REGISTERED"


def test_partly_settled_is_running() -> None:
    assert _stage_status(_counts(COMPLETED=8), total=16) == "RUNNING"
