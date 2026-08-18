"""상태 머신이 «끊기지 않았는가».

상태 전이표와 코드가 어긋나도 실행해 보기 전에는 모른다 — 어긋난 자리의
파일은 어느 단계도 집어가지 않아서, 「돌긴 도는데 몇 건이 안 넘어간다」로만
나타난다. 그것을 여기서 잡는다.
"""

from __future__ import annotations

import pytest

from ardp.app.pipeline.state import (
    STAGE_BY_NAME,
    STAGES,
    TERMINAL,
    Status,
    Step,
    conveyor,
    stage_consuming,
)


def test_the_conveyor_is_an_unbroken_chain() -> None:
    """앞 단계의 produces 가 뒤 단계의 consumes 여야 한다.

    이 사슬이 끊기면 그 상태의 파일은 «영원히» 대기열에 남는다.
    """
    chain = conveyor()
    for previous, following in zip(chain, chain[1:], strict=False):
        assert previous.produces is following.consumes, (
            f"{previous.name} → {following.name} 사이가 끊겼다: "
            f"{previous.produces} != {following.consumes}"
        )


def test_the_chain_starts_at_discovered_and_ends_at_analyzed() -> None:
    """DELIVERED 가 아니라 ANALYZED 에서 멈춘다 — 그 뒤는 `job_finalize` 가
    Job 전체를 보고 한 번에 한다(파일 단위 Stage 가 아니다). 이유는
    state.py 모듈 docstring 참고.
    """
    chain = conveyor()
    assert chain[0].consumes is Status.DISCOVERED
    assert chain[-1].produces is Status.ANALYZED


def test_every_waiting_status_has_a_stage_that_picks_it_up() -> None:
    """대기열인데 집어가는 단계가 없는 상태가 있으면 안 된다."""
    orphaned = [
        status for status in Status if status not in TERMINAL and stage_consuming(status) is None
    ]
    assert not orphaned, f"집어가는 단계가 없는 상태: {orphaned}"


def test_no_status_is_produced_twice() -> None:
    """두 단계가 같은 상태를 만들면 「누가 만든 것인지」를 알 수 없다."""
    produced = [s.produces for s in conveyor()]
    assert len(produced) == len(set(produced)), f"중복 생성: {produced}"


def test_stage_names_are_unique() -> None:
    assert len(STAGE_BY_NAME) == len(STAGES)


@pytest.mark.parametrize(
    ("name", "claims"),
    [
        ("discover", False),  # DB 안에서만 움직인다
        ("ingest", True),  # 중복 다운로드 방지
        ("extract_submit", True),  # 중복 제출 = 외주 비용 2배
        ("extract_poll", False),  # 벌크 조회라 수 초
        ("analyze_submit", True),
        ("analyze_poll", False),
    ],
)
def test_claiming_matches_the_design_table(name: str, claims: bool) -> None:
    """선점 규칙이 표와 맞는가. 제출 단계에서 이것이 틀리면 «외주 비용»으로 나타난다."""
    assert STAGE_BY_NAME[name].claims is claims


def test_only_ingest_is_scoped_per_connection() -> None:
    """소스 세션 상한이 걸리는 것은 소스에 붙는 단계뿐이다."""
    scoped = [s.name for s in STAGES if s.per_connection]
    assert scoped == ["ingest"]


def test_submission_stages_consume_the_external_budget() -> None:
    spending = [s.name for s in STAGES if s.consumes_budget]
    assert spending == ["extract_submit", "analyze_submit"]


def test_submit_and_poll_share_a_lineage_step() -> None:
    """제출과 폴링은 «같은 단계의 시작과 끝»이라 이벤트에서 하나로 접힌다."""
    assert STAGE_BY_NAME["extract_submit"].step is Step.EXTRACT
    assert STAGE_BY_NAME["extract_poll"].step is Step.EXTRACT
    assert STAGE_BY_NAME["analyze_submit"].step is Step.ANALYZE
    assert STAGE_BY_NAME["analyze_poll"].step is Step.ANALYZE
