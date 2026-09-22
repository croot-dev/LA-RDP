"""orc_run.input_name 이 Run 객체로 올라오는 경로만 본다.

DB 없이 행 매핑 하나를 본다. 실제 SQL 은 integration-tests 가 본다.
"""

from __future__ import annotations

from typing import Any

from ardp_app_orchestrator.adapters.transitions import to_run


def _row(**over: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "run_id": "11111111-0000-5000-8000-000000000001",
        "attempt_seq": 1,
        "job_id": 7,
        "module_id": 1,
        "status": "REGISTERED",
        "run_type": "1-file",
        "input_uri": "XM-1452",
    }
    row.update(over)
    return row


def test_the_name_comes_through() -> None:
    run = to_run(_row(input_name="로그인 실패 시 재시도 정책"))
    assert run.input_name == "로그인 실패 시 재시도 정책"


def test_a_row_without_a_name_is_none() -> None:
    """2단계 이후 run 과 013 이전에 등록된 run 이 이 모양이다."""
    assert to_run(_row()).input_name is None
