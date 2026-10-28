"""전송 회복력 — run 단위 백오프 (ddl/020 · 설계 0008 R2).

① 429 의 Retry-After — 선점을 풀 때 그만큼 다시 집지 않는다. 센서도 빈 런을 안 띄운다
② 재시도 백오프 — 실패로 열린 다음 시도는 미래의 not_before 를 갖는다
"""

from __future__ import annotations

from ardp_handler.adapters.transitions import Transitions
from ardp_handler.state import RunStatus

EXTRACTOR = ("ardp-extractor", "main")


def _module(repo: Transitions, pair: tuple[str, str]):
    module = repo.module(*pair)
    assert module is not None
    return module


def test_retry_after_keeps_the_run_out_of_the_queue(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("429")
    run_id = make_runs(job_id, *EXTRACTOR, status="REQUESTED")
    module = _module(repo, EXTRACTOR)
    (claimed,) = repo.claim(module, limit=10, stale_minutes=30)

    repo.release(claimed.run_id, attempt_seq=claimed.attempt_seq, delay_seconds=120)
    db.commit()

    assert repo.pending(module.module_id, stale_minutes=30) is False, "미뤘는데 센서가 집으려 한다"
    assert repo.claim(module, limit=10, stale_minutes=30) == []
    (run,) = repo.stage_runs(job_id, module.module_id)
    assert run.run_id == run_id and run.status is RunStatus.REQUESTED
    assert run.not_before is not None and run.requested_at is None


def test_release_without_delay_keeps_today_s_behaviour(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("연결 실패")
    make_runs(job_id, *EXTRACTOR, status="REQUESTED")
    module = _module(repo, EXTRACTOR)
    (claimed,) = repo.claim(module, limit=10, stale_minutes=30)
    repo.release(claimed.run_id, attempt_seq=claimed.attempt_seq)
    db.commit()
    assert len(repo.claim(module, limit=10, stale_minutes=30)) == 1


def test_a_retry_attempt_waits_for_its_backoff(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("5xx")
    run_id = make_runs(job_id, *EXTRACTOR, status="RUNNING")

    confirmed = repo.fail(
        run_id,
        status_msg="500",
        max_attempt=3,
        attempt_seq=1,
        backoff_base_seconds=60,
        backoff_max_seconds=600,
    )
    db.commit()

    assert confirmed is False
    retry = repo.run(run_id)
    assert retry.attempt_seq == 2 and retry.status is RunStatus.REQUESTED
    seconds = db.execute(
        "SELECT extract(epoch FROM not_before - now()) AS s FROM ardp.orc_run"
        " WHERE run_id = %s AND attempt_seq = 2",
        (run_id,),
    ).fetchone()["s"]
    assert 25 <= seconds <= 95, f"60초 × 지터(0.5~1.5) 범위가 아니다: {seconds}"
    assert repo.claim(_module(repo, EXTRACTOR), limit=10, stale_minutes=30) == []


def test_without_backoff_the_retry_is_claimable_at_once(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("백오프 꺼짐")
    run_id = make_runs(job_id, *EXTRACTOR, status="RUNNING")
    repo.fail(run_id, status_msg="500", max_attempt=3, attempt_seq=1)
    db.commit()
    assert len(repo.claim(_module(repo, EXTRACTOR), limit=10, stale_minutes=30)) == 1
