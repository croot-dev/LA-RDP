"""화면 칸 이름의 정본은 `PIPELINE` 표다

파이프라인은 여섯 단계인데 화면은 다섯 칸이다. 그 짝을 질의에 `VALUES` 로 박으면
단계가 느는 날 SQL 을 고쳐야 하고, 표와 SQL 이 갈렸는지는 돌려 봐야 안다.
그래서 표가 정본이고 질의는 그것을 «받는다».
"""

from __future__ import annotations

from ardp_app_orchestrator.stages.table import (
    PIPELINE,
    SCREEN_STAGES,
    as_arrays,
    stages_of,
)


def test_every_stage_names_a_screen_cell() -> None:
    """빈 `stage_id` 가 하나라도 있으면 그 단계는 화면에서 사라진다."""
    missing = [f"{s.component_nm}/{s.module_nm}" for s in PIPELINE if not s.stage_id]
    assert not missing, f"화면 칸 이름이 없는 단계: {missing}"


def test_the_screen_order_follows_the_pipeline() -> None:
    """칸 순서는 `PIPELINE` 에서 «처음 나온 순서»다.

    따로 적으면 단계를 끼워 넣을 때 두 곳을 고쳐야 하고, 안 고치면 화면의
    칸 순서만 옛 파이프라인으로 남는다.
    """
    seen: list[str] = []
    for stage in PIPELINE:
        if stage.stage_id not in seen:
            seen.append(stage.stage_id)
    assert tuple(seen) == SCREEN_STAGES


def test_the_screen_has_five_cells() -> None:
    """설계서(`docs/design/0002`) §2 가 정한 다섯 칸 그대로."""
    assert SCREEN_STAGES == ("ingest", "extract", "semantic", "relation", "package")


def test_package_is_two_stages_and_publishing_is_last() -> None:
    """봉인과 발행이 한 칸이다.

    순서가 뒤집히면 질의의 `array_agg(... ORDER BY seq DESC)[1]` 이 봉인을 집어
    「봉인이 끝나면 100%」가 된다 — 팩이 목적지에 안 갔는데 끝으로 보인다.
    """
    parts = stages_of("package")
    assert [s.module_nm for s in parts] == ["bundling", "publishing"]
    assert parts[-1].to_destination


def test_the_other_cells_are_one_stage_each() -> None:
    for stage_id in ("ingest", "extract", "semantic", "relation"):
        assert len(stages_of(stage_id)) == 1, f"{stage_id} 가 한 단계가 아니다"


def test_an_unknown_cell_is_empty_not_an_error() -> None:
    """모르는 칸은 빈 튜플이다. 「내 일 아님」과 「고장」은 별개다."""
    assert stages_of("nope") == ()


def test_the_arrays_carry_the_whole_table() -> None:
    """질의에 넘길 배열. 길이가 하나라도 다르면 `unnest` 가 행을 잃는다."""
    arrays = as_arrays()

    assert set(arrays) == {
        "seqs",
        "components",
        "modules",
        "run_types",
        "stage_ids",
    }
    assert all(len(value) == len(PIPELINE) for value in arrays.values())
    assert arrays["seqs"] == [s.sequence_no for s in PIPELINE]
    assert arrays["stage_ids"] == [s.stage_id for s in PIPELINE]


def test_the_screen_stages_are_five_in_pipeline_order() -> None:
    """단계는 여섯인데 화면 칸은 다섯이다. 패키저 둘이 한 칸으로 합쳐진다."""
    assert SCREEN_STAGES == ("ingest", "extract", "semantic", "relation", "package")
    assert [s.stage_id for s in stages_of("package")] == ["package", "package"]
    assert [s.module_nm for s in stages_of("package")] == ["bundling", "publishing"]


def test_the_query_arrays_no_longer_carry_cell_ids() -> None:
    """조회 질의는 `stage_id` 로 접는다. `cell_id` 는 없앴다."""
    arrays = as_arrays()
    assert "cell_ids" not in arrays
    assert arrays["stage_ids"] == [s.stage_id for s in PIPELINE]


def test_the_arrays_keep_the_pipeline_order() -> None:
    """`seq` 가 오름차순이어야 질의의 누적합(생존 분모)이 파이프라인 순서다."""
    assert as_arrays()["seqs"] == sorted(as_arrays()["seqs"])
