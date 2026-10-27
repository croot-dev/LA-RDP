"""진행 다섯 항목 — 질의 «하나»가 만든다

`docs/design/0002-job-list-and-detail-query.md` §5 의 규칙이 전부 SQL 안에
있으므로, 그 규칙의 검사도 실제 Postgres 위에서 돈다. 여기서 못 박는 것은 여섯이다.

    ① 최신 시도만 센다 — 시도가 셋이어도 run 은 하나다
    ② 모수는 «생존 분모» — 앞 단계에서 죽은 파일은 모수에서 빠진다
    ③ 관계분석의 모수는 `n(n-1)/2`
    ④ 패키저는 봉인 + 발행을 한 항목으로 합친다
    ⑤ `counts` 는 `orc_run.status` 여섯 값을 그대로 센다
    ⑥ 퍼센트는 「끝난 행 / 모수」이고 `status` 는 그 퍼센트에서 나온다
"""

from __future__ import annotations

from ardp_handler.adapters.transitions import Transitions

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")
RELATION = ("ardp-domain-context-relation", "relation_analysis")
BUNDLING = ("ardp-packager", "bundling")
PUBLISHING = ("ardp-packager", "publishing")

INGEST = "ingest"
EXTRACT = "extract"
SEM = "semantic"
REL = "relation"
PACKAGE = "package"

#: 상태 일곱이 모두 0 인 `counts`. 검사는 여기에 필요한 것만 덮어써서 «전체»를
#: 비교한다. 관심 있는 키만 보면 다른 키가 틀려도 초록이 된다.
#: `standby`(검수 대기)는 019 에서 더해졌다.
ZERO = {
    "registered": 0,
    "requested": 0,
    "standby": 0,
    "running": 0,
    "completed": 0,
    "failed": 0,
    "aborted": 0,
}


def counts(total: int | None, **rest: int) -> dict:
    return {"total": total, **ZERO, **rest}


def progress_of(db, job_id: int):
    db.commit()
    return Transitions(db).job_progress([job_id])[job_id]


#: 단계 시간은 `test_job_detail_screen.py` 가 검사한다. 여기서는 집계만 비교한다.
_TIMES = {"started_at", "finished_at", "elapsed_seconds"}


def cell(view, stage_id: str) -> dict:
    found = next(s for s in view.stages if s["id"] == stage_id)
    return {k: v for k, v in found.items() if k not in _TIMES}


# ── ① 최신 시도만 센다 ──────────────────────────────────────────────


def test_a_run_is_counted_once_no_matter_how_many_attempts(db, make_job, make_runs) -> None:
    """같은 `run_id` 에 시도가 셋 — 개발서버에 실제로 있는 모양이다.

    1·2차가 `FAILED` 로 남아 있으므로 안 거르면 「완료 1 · 실패 2」가 되고
    run 하나가 세 건으로 세인다.
    """
    job_id = make_job("세 번 만에 된 Job")
    run_id = make_runs(job_id, *CONNECTOR, status="FAILED", attempt_seq=1)
    make_runs(job_id, *CONNECTOR, status="FAILED", attempt_seq=2, run_id=run_id)
    make_runs(job_id, *CONNECTOR, status="COMPLETED", attempt_seq=3, run_id=run_id)

    view = progress_of(db, job_id)

    assert view.file_count == 1, "시도 셋이 세 건으로 세였다"
    assert cell(view, INGEST) == {
        "id": INGEST,
        "status": "DONE",
        "percent": 100,
        "counts": counts(1, completed=1),
    }
    assert view.failed_files == 0, "닫힌 옛 시도가 실패로 남았다"


# ── ② 생존 분모 ─────────────────────────────────────────────────────


def test_a_fresh_job_shows_one_started_cell(db, make_job, make_runs) -> None:
    """등록만 된 Job — 1단계 run 이 `REGISTERED` 로만 있다.

    그 항목은 `registered` 가 74 이고 나머지 넷은 `total` 이 `null` 이다.
    「아직 안 왔다」와 「0건 처리했다」는 다른 사건이다.
    """
    job_id = make_job("저장만 한 Job", status="DRAFT")
    make_runs(job_id, *CONNECTOR, status="REGISTERED", count=74)

    view = progress_of(db, job_id)

    assert view.file_count == 74
    assert cell(view, INGEST) == {
        "id": INGEST,
        "status": "DRAFT",
        "percent": 0,
        "counts": counts(74, registered=74),
    }
    assert cell(view, EXTRACT)["counts"]["total"] is None
    assert view.percent == 0


def test_the_denominator_is_the_file_count_while_nothing_died(db, make_job, make_runs) -> None:
    """앞 단계에 실패가 없으면 뒤 단계 모수는 전체 파일 수 그대로다.

    그 단계의 run 수를 모수로 쓰면 안 된다 — run 은 앞 단계가 끝난 건에만
    생기므로 모수가 계속 늘고, 그러면 퍼센트가 «내려간다».
    """
    job_id = make_job("수집 중")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=21)
    make_runs(job_id, *CONNECTOR, status="RUNNING", count=4)
    make_runs(job_id, *CONNECTOR, status="REQUESTED", count=71)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=18)
    make_runs(job_id, *EXTRACTOR, status="RUNNING", count=2)
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", count=1)

    view = progress_of(db, job_id)

    assert view.file_count == 96
    #: `21 / 96 = 21.875` 를 버린 값이다. 반올림이면 22 가 되어 실제보다 높다 (§5.3).
    assert cell(view, INGEST) == {
        "id": INGEST,
        "status": "RUNNING",
        "percent": 21,
        "counts": counts(96, completed=21, running=4, requested=71),
    }
    #: 추출 행은 21개뿐인데 모수는 96 이다. 그 21 을 모수로 쓰면 「18/21 = 85」가
    #: 되고, 나머지가 도착하는 순간 18 로 내려간다.
    assert cell(view, EXTRACT) == {
        "id": EXTRACT,
        "status": "RUNNING",
        "percent": 18,
        "counts": counts(96, completed=18, running=2, requested=1),
    }


def test_the_denominator_drops_by_what_died_upstream(db, make_job, make_runs) -> None:
    """수집에서 2건이 죽으면 추출의 모수는 148 이다.

    150 으로 고정하면 추출이 다 끝나도 `148/150` 에서 멈춘다 — 그 2건은
    애초에 추출로 오지 않는다.
    """
    job_id = make_job("2건이 죽은 Job")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=148)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=120)
    make_runs(job_id, *EXTRACTOR, status="RUNNING", count=6)
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", count=20)

    view = progress_of(db, job_id)

    #: 추출 행은 146 개다. 모수 148 이 그 행 수와 «다르다»는 것이 이 검사의 요지다.
    assert cell(view, EXTRACT)["counts"]["total"] == 148
    assert cell(view, EXTRACT)["counts"]["completed"] == 120
    assert cell(view, SEM)["counts"]["total"] is None, "아직 안 온 항목은 null 이다"


def test_aborted_files_also_leave_the_denominator(db, make_job, make_runs) -> None:
    """취소로 닫힌 run 도 다음 단계에 안 온다. `FAILED` 와 같이 뺀다."""
    job_id = make_job("취소된 Job", status="CANCELED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=100)
    make_runs(job_id, *CONNECTOR, status="ABORTED", count=50)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=90)

    view = progress_of(db, job_id)

    assert cell(view, INGEST)["counts"]["aborted"] == 50
    assert cell(view, EXTRACT)["counts"]["total"] == 100
    assert cell(view, EXTRACT)["counts"]["completed"] == 90


def test_an_n_file_failure_does_not_shrink_the_denominator(db, make_job, make_runs) -> None:
    """`n-file` run 하나가 실패한 것은 «파일 하나»가 죽은 것이 아니다.

    행 수를 파일 수로 착각해 빼면 뒤 단계 모수가 이유 없이 1 씩 줄어든다. 의미 분석은
    2026-10-15 부터 1-file 이라 n-file 의 첫 자리는 관계 분석이다 — 그것이 실패해도
    패키징의 모수(봉인 1 + 발행 1)는 그대로다.
    """
    job_id = make_job("관계분석이 실패한 Job", status="FAILED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=150)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=150)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", count=150)
    make_runs(job_id, *RELATION, status="FAILED", run_type="n-file")
    make_runs(job_id, *BUNDLING, status="REQUESTED", run_type="n-file")

    view = progress_of(db, job_id)

    assert cell(view, SEM)["counts"]["total"] == 150
    assert cell(view, REL)["counts"]["total"] == 150 * 149 // 2
    assert cell(view, PACKAGE)["counts"]["total"] == 2


# ── ③ 관계분석의 모수는 n(n-1)/2 ────────────────────────────────────


def test_relation_counts_pairs(db, make_job, make_runs) -> None:
    """살아온 파일이 145 면 모수는 `145×144/2` 다.

    `completed` 는 1 이다 — run 이 한 행이므로. 모수만 페어다.
    """
    job_id = make_job("관계분석 끝")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=148)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=145)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=3)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")

    view = progress_of(db, job_id)

    #: 페어 10440 중 run 한 행이라 퍼센트는 0 으로 떨어진다. 상태는 그것을
    #: 따라가지 않는다 — 끝난 행이 있으므로 `RUNNING` 이다. 모수를 채울 수 없어
    #: `DONE` 에는 못 간다 (§5.2).
    assert cell(view, REL) == {
        "id": REL,
        "status": "RUNNING",
        "percent": 0,
        "counts": counts(145 * 144 // 2, completed=1),
    }
    assert cell(view, SEM)["counts"]["total"] == 145, "의미분석은 페어가 아니라 파일이다"


def test_relation_is_null_before_it_starts(db, make_job, make_runs) -> None:
    job_id = make_job("관계분석 전")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)

    assert cell(progress_of(db, job_id), REL)["counts"]["total"] is None


# ── ④ 패키저는 봉인 + 발행을 합친다 ─────────────────────────────────


def test_package_merges_bundling_and_publishing(db, make_job, make_runs) -> None:
    """모수는 2 다 — 봉인 한 행, 발행 한 행.

    파일 수로 환산하면 팩 하나를 만든 단계가 「420건 처리」로 보인다.
    """
    job_id = make_job("발행 중")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=420)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=420)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *BUNDLING, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *PUBLISHING, status="RUNNING", run_type="n-file")

    view = progress_of(db, job_id)

    #: 봉인은 끝났고 발행이 도는 중 — 둘 중 하나가 끝났으므로 50% 다.
    assert cell(view, PACKAGE) == {
        "id": PACKAGE,
        "status": "RUNNING",
        "percent": 50,
        "counts": counts(2, completed=1, running=1),
    }
    assert [s["id"] for s in view.stages] == [INGEST, EXTRACT, SEM, REL, PACKAGE]


def test_package_sums_the_counts_of_both_modules(db, make_job, make_runs) -> None:
    """패키징 칸은 봉인과 발행의 상태 수를 더한다."""
    job_id = make_job("봉인 실패", status="FAILED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=10)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", count=10)
    make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")
    make_runs(job_id, *BUNDLING, status="FAILED", run_type="n-file")

    view = progress_of(db, job_id)

    #: 봉인 실패로 발행 run 이 생기지 않아 끝난 행이 1/2 이다. 칸이 다 끝나지 않았으므로
    #: 칸의 상태는 «Job 상태를 따른다» — Job 이 FAILED 로 닫혔으니 `FAILED` 다
    #: (`job_progress` 의 staged 절). 실패 수는 `counts.failed` 가 낸다 (2d3b93c).
    assert cell(view, PACKAGE) == {
        "id": PACKAGE,
        "status": "FAILED",
        "percent": 50,
        "counts": counts(2, failed=1),
    }
    #: Job 머리의 수는 단계 구분 없이 실패한 run 을 다 더한 값이다.
    #: 각 항목 `counts.failed` 의 합과 맞아야 사람이 두 수를 대조할 수 있다.
    assert view.failed_files == 1
    assert view.failed_files == sum(s["counts"]["failed"] for s in view.stages)


def test_package_is_null_only_when_neither_module_started(db, make_job, make_runs) -> None:
    idle = make_job("봉인 전")
    make_runs(idle, *CONNECTOR, status="COMPLETED", count=10)

    started = make_job("봉인 중")
    make_runs(started, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(started, *BUNDLING, status="RUNNING", run_type="n-file")

    db.commit()
    views = Transitions(db).job_progress([idle, started])

    assert cell(views[idle], PACKAGE)["counts"]["total"] is None
    assert cell(views[started], PACKAGE)["counts"] == counts(2, running=1)


# ── ⑤ counts 는 상태 여섯을 그대로 센다 ─────────────────────────────


def test_every_status_is_a_key_even_at_zero(db, make_job, make_runs) -> None:
    """키가 빠지면 화면의 배지가 사라지고, 사람은 그 상태의 run 이 없는 것이
    아니라 기능이 없다고 읽는다.
    """
    job_id = make_job("한 상태만")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)

    for stage in progress_of(db, job_id).stages:
        assert set(stage) == {"id", "status", "percent", "counts", *_TIMES}
        assert set(stage["counts"]) == {
            "total",
            "registered",
            "requested",
            "standby",
            "running",
            "completed",
            "failed",
            "aborted",
        }


def test_the_seven_statuses_are_counted_apart(db, make_job, make_runs) -> None:
    """일곱 상태가 한 항목 안에서 각각 세인다. `STANDBY`(검수 대기)는 019."""
    job_id = make_job("상태가 다 있는 Job")
    make_runs(job_id, *CONNECTOR, status="REGISTERED", count=1)
    make_runs(job_id, *CONNECTOR, status="REQUESTED", count=2)
    make_runs(job_id, *CONNECTOR, status="RUNNING", count=3)
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=4)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=5)
    make_runs(job_id, *CONNECTOR, status="ABORTED", count=6)
    make_runs(job_id, *CONNECTOR, status="STANDBY", count=7)

    assert cell(progress_of(db, job_id), INGEST)["counts"] == {
        "total": 28,
        "registered": 1,
        "requested": 2,
        "standby": 7,
        "running": 3,
        "completed": 4,
        "failed": 5,
        "aborted": 6,
    }


# ── ⑥ 퍼센트는 끝난 행 / 모수 ───────────────────────────────────────


def test_the_percent_counts_failures_as_settled(db, make_job, make_runs) -> None:
    """실패한 행도 그 단계에서 더 안 움직이므로 처리로 친다.

    성공만 세면 실패가 한 건이라도 있는 Job 은 어떤 항목도 100% 에 못 간다.
    """
    job_id = make_job("추출에서 3건 실패")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=148)
    make_runs(job_id, *CONNECTOR, status="FAILED", count=2)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=145)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=3)

    view = progress_of(db, job_id)

    #: 145 완료 + 3 실패 = 148, 모수 148 → 100% 다.
    assert cell(view, EXTRACT)["percent"] == 100
    assert cell(view, EXTRACT)["counts"]["completed"] == 145
    assert cell(view, EXTRACT)["counts"]["failed"] == 3


def test_the_job_percent_is_the_mean_of_five_cells(db, make_job, make_runs) -> None:
    """run 수로 가중하지 않는다. 수집 15만 건짜리 Job 의 진행률이 수집 하나로
    결정되면 뒤 네 단계가 화면에서 사라진다.
    """
    job_id = make_job("절반쯤")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=5)
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", count=5)

    view = progress_of(db, job_id)

    assert cell(view, INGEST)["percent"] == 100
    assert cell(view, EXTRACT)["percent"] == 50
    assert view.percent == (100 + 50 + 0 + 0 + 0) // 5


def test_an_n_file_cell_stays_low_until_its_row_finishes(db, make_job, make_runs) -> None:
    """관계 분석 run 이 끝나도 모수가 문서 쌍의 수라 퍼센트는 낮게 남는다.

    이것이 「모수는 생존수, 분자는 행 수」의 결과다. `1 / 45` 를 보여주면서
    100% 라고 쓰면 화면이 스스로 모순된다. 의미 분석은 2026-10-15 부터 1-file 이라
    n-file 의 첫 자리는 관계 분석이다.
    """
    job_id = make_job("관계분석 끝")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=10)
    make_runs(job_id, *SEMANTIC, status="COMPLETED", count=10)
    make_runs(job_id, *RELATION, status="COMPLETED", run_type="n-file")

    view = progress_of(db, job_id)

    assert cell(view, REL) == {
        "id": REL,
        "status": "RUNNING",
        "percent": 2,
        "counts": counts(10 * 9 // 2, completed=1),
    }


# ── ⑦ 단계 상태 넷 ──────────────────────────────────────────────────


def test_the_stage_status_comes_from_the_rows(db, make_job, make_runs) -> None:
    """상태 넷이 행에서 나온다. 일부 실패는 단계 실패가 아니다.

        FAILED    끝난 행 = 모수, 성공 0건
        DONE      끝난 행 = 모수, 성공 1건 이상
        RUNNING   열린 행이 있거나 끝난 행이 있다
        DRAFT     행이 없다

    퍼센트에서 파생시키지 않는 이유는 `test_a_queued_stage_is_running` 과
    `test_a_stage_is_done_only_when_every_row_settled` 에 있다.

    `orc_run.status` 는 run 의 상태이고 이것은 «단계»의 상태다. 단계에 상태를
    적을 자리가 아직 없어 조회 때 만든다 (`ardp.orc_job_stage` 예정).
    """
    done = make_job("전부 끝난 단계")
    make_runs(done, *CONNECTOR, status="COMPLETED", count=4)

    running = make_job("절반쯤 간 단계")
    make_runs(running, *CONNECTOR, status="COMPLETED", count=2)
    make_runs(running, *CONNECTOR, status="REQUESTED", count=2)

    failed = make_job("한 건이 실패한 단계")
    make_runs(failed, *CONNECTOR, status="COMPLETED", count=3)
    make_runs(failed, *CONNECTOR, status="FAILED", count=1)

    db.commit()
    views = Transitions(db).job_progress([done, running, failed])

    assert cell(views[done], INGEST)["status"] == "DONE"
    assert cell(views[running], INGEST)["status"] == "RUNNING"
    #: 3 완료 + 1 실패 = 4/4 이고 성공이 있으므로 `DONE` 이다.
    assert cell(views[failed], INGEST)["percent"] == 100
    assert cell(views[failed], INGEST)["status"] == "DONE"


def test_a_queued_stage_is_running(db, make_job, make_runs) -> None:
    """행이 대기열에 올라 있으면 하나도 안 끝났어도 `RUNNING` 이다.

    개발서버 Job 80 이 이 모양이었다 — 추출에 1550건이 `REQUESTED` 인데 화면은
    「작성 중」이었다. 끝난 행이 없어 퍼센트가 0 이고, 그 0 이 `DRAFT` 로 떨어졌다.
    「아직 안 왔다」와 「왔는데 아직 안 끝났다」는 다른 사건이다.
    """
    job_id = make_job("대기열만 있는 단계")
    make_runs(job_id, *CONNECTOR, status="REQUESTED", count=4)

    view = progress_of(db, job_id)

    assert cell(view, INGEST)["percent"] == 0
    assert cell(view, INGEST)["status"] == "RUNNING"


def test_a_huge_stage_is_running_from_the_first_file(db, make_job, make_runs) -> None:
    """모수가 크면 반올림이 퍼센트를 0 으로 내린다. 상태는 그것을 따라가면 안 된다.

    개발서버 Job 80 은 대상이 60455 건이라 302 건을 수집할 때까지 퍼센트가 0 이었다
    (`round(302 * 100 / 60455) = 0`). 여기서는 같은 일이 201 건에서 일어난다.
    """
    job_id = make_job("대상이 많은 단계")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=1)
    make_runs(job_id, *CONNECTOR, status="REQUESTED", count=200)

    view = progress_of(db, job_id)

    assert cell(view, INGEST)["counts"]["total"] == 201
    assert cell(view, INGEST)["percent"] == 0
    assert cell(view, INGEST)["status"] == "RUNNING"


def test_a_stage_is_done_only_when_every_row_settled(db, make_job, make_runs) -> None:
    """`DONE` 은 퍼센트가 아니라 「끝난 행 = 모수」로 판정한다.

    201 건 중 200 건이 끝나면 반올림이 100 을 만든다
    (`round(200 * 100 / 201) = 100`). 한 건이 아직 도는데 `DONE` 이면 화면이 끝났다고
    말하게 된다. 퍼센트도 99 에서 멈춘다 — 100% 는 「끝났다」와 같은 뜻이어야 한다.
    """
    job_id = make_job("한 건만 남은 단계")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=200)
    make_runs(job_id, *CONNECTOR, status="REQUESTED", count=1)

    view = progress_of(db, job_id)

    assert cell(view, INGEST)["counts"]["total"] == 201
    assert cell(view, INGEST)["percent"] == 99
    assert cell(view, INGEST)["status"] == "RUNNING"


def test_a_stage_without_runs_is_draft(db, make_job, make_runs) -> None:
    """run 이 아직 안 온 단계도 `DRAFT` 다. 대기와 미착수를 가르지 않는다."""
    job_id = make_job("수집만 끝난 Job")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=3)

    view = progress_of(db, job_id)

    assert cell(view, INGEST)["status"] == "DONE"
    for cell_id in (EXTRACT, SEM, REL, PACKAGE):
        assert cell(view, cell_id)["status"] == "DRAFT"
        assert cell(view, cell_id)["counts"]["total"] is None


def test_a_canceled_stage_is_not_failed(db, make_job, make_runs) -> None:
    """취소로 닫힌 run 은 실패가 아니다. 사유는 `issues.error` 에 있다."""
    job_id = make_job("취소된 Job", status="CANCELED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=6)
    make_runs(job_id, *CONNECTOR, status="ABORTED", count=4)

    view = progress_of(db, job_id)

    assert cell(view, INGEST)["counts"]["aborted"] == 4
    assert cell(view, INGEST)["status"] == "DONE", "취소가 실패로 세였다"
    assert view.failed_files == 0


# ── 현재 단계 · 실패 수 · 가장자리 ──────────────────────────────────


def test_current_stage_prefers_what_is_running(db, make_job, make_runs) -> None:
    """추출에서 3건이 실패했어도 Job 이 의미분석에서 돌고 있으면
    사람이 봐야 할 곳은 의미분석이다. 실패는 `failed_files` 가 따로 말한다.
    """
    job_id = make_job("병목은 앞이 아니다")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=150)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=147)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=3)
    make_runs(job_id, *SEMANTIC, status="RUNNING", run_type="n-file")

    view = progress_of(db, job_id)

    assert view.current_stage == SEM
    assert view.failed_files == 3


def test_current_stage_falls_back_to_the_failed_cell(db, make_job, make_runs) -> None:
    """도는 것이 없으면 멈춘 자리를 가리킨다."""
    job_id = make_job("추출에서 멈춤", status="FAILED")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=100)
    make_runs(job_id, *EXTRACTOR, status="FAILED", count=47)

    assert progress_of(db, job_id).current_stage == EXTRACT


def test_current_stage_falls_back_to_the_last_started_cell(db, make_job, make_runs) -> None:
    """전부 끝난 Job 은 마지막 항목이다."""
    job_id = make_job("끝난 Job", status="DONE")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", count=10)
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", count=10)
    for stage in (SEMANTIC, RELATION, BUNDLING, PUBLISHING):
        make_runs(job_id, *stage, status="COMPLETED", run_type="n-file")

    assert progress_of(db, job_id).current_stage == PACKAGE


def test_a_job_without_runs_still_answers(db, make_job) -> None:
    """run 이 하나도 없는 Job 도 다섯 항목이 나와야 한다.

    빈 배열을 주면 화면이 항목을 못 그리고, 사람은 기능이 고장 난 것으로 읽는다.
    """
    job_id = make_job("아직 아무것도 없는 Job", status="DRAFT")

    view = progress_of(db, job_id)

    assert view.file_count == 0
    assert view.percent == 0
    assert view.current_stage is None
    assert [s["id"] for s in view.stages] == [INGEST, EXTRACT, SEM, REL, PACKAGE]
    assert all(s["counts"]["total"] is None for s in view.stages)


def test_a_retired_module_does_not_break_the_answer(db, make_job, make_runs) -> None:
    """`is_enabled = false` 로 내려간 옛 모듈의 run 이 남아 있다 (`ddl/008`).

    표에 없는 짝에서 죽으면 그 시절 Job 이 목록에서 통째로 사라진다.
    """
    job_id = make_job("옛 모듈만 있는 Job", status="DONE")
    make_runs(job_id, "ardp-connector", "deliver", status="COMPLETED", run_type="n-file")

    view = progress_of(db, job_id)

    assert view.file_count == 0
    assert len(view.stages) == 5


def test_many_jobs_come_back_from_one_call(db, make_job, make_runs) -> None:
    """호출 «한 번»이 Job 20건의 진행을 다 준다.

    Job 마다 부르면 목록 한 쪽이 20 질의가 되고, 그 자리는 목록이 커질수록
    느려진다.

    이 검사는 «호출 횟수»를 볼 뿐 SQL 실행 횟수를 세지 않는다. 지금
    `job_progress` 안에 `execute` 가 하나뿐이라 그 둘이 같지만, 그 안에서
    반복을 돌면 이 검사는 그대로 초록이다.
    """
    ids = [make_job(f"Job {index}") for index in range(20)]
    for job_id in ids:
        make_runs(job_id, *CONNECTOR, status="COMPLETED", count=1)

    db.commit()
    views = Transitions(db).job_progress(ids)

    assert set(views) == set(ids)
    assert all(views[job_id].file_count == 1 for job_id in ids)


def test_no_job_ids_is_an_empty_answer(db) -> None:
    """빈 목록에 질의를 보내지 않는다 — `ANY('{}')` 는 전체 스캔의 입구다."""
    assert Transitions(db).job_progress([]) == {}
