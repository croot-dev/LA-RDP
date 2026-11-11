"""우리 쪽 취소 (ddl/021 · 설계 0008 §5A).

컴포넌트에는 아무것도 보내지 않는다. 열린 run 을 전부 ABORTED 로 접고, 보낸 run 은
컴포넌트가 끝까지 처리하는 동안 in-flight 로 계속 센다(좀비). 늦은 콜백은 200 already 이고
좀비 셈은 그때 끝난다.

    ① 취소 — 대기열 · 검수 대기 · 보낸 것이 전부 ABORTED, Job 은 DONE, 다음 단계는 안 열림
    ② 좀비 — 보낸 것만 aborted_at 이 있고, 실행 타임아웃 안이면 in-flight 로 센다
    ③ 늦은 콜백 — already · 결과를 쓰지 않음 · 좀비 셈 끝
    ④ 거절 — 진행 중이 아니면 409
    ⑤ API
"""

from __future__ import annotations

import pytest
from ardp_handler import identity
from ardp_handler.adapters.transitions import Transitions
from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.stages.table import stage_of
from ardp_handler.state import JobStatus, RunStatus
from fastapi.testclient import TestClient

EXTRACTOR = ("ardp-extractor", "main")


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://handler.test:3071",
        callback_secret="s",
        _env_file=None,
    )


def _job_with_three_runs(db, make_job, make_runs) -> tuple[int, str, str, str]:
    job_id = make_job("취소 대상")
    queued = make_runs(job_id, *EXTRACTOR, status="REQUESTED")
    review = make_runs(job_id, *EXTRACTOR, status="STANDBY")
    sent = make_runs(job_id, *EXTRACTOR, status="RUNNING", requested_at="now()")
    db.commit()
    return job_id, queued, review, sent


def test_cancel_folds_every_open_run_and_closes_the_job(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id, queued, review, sent = _job_with_three_runs(db, make_job, make_runs)

    assert external.cancel_job(repo, job_id, cancelled_by="kim") == 3
    db.commit()

    for run_id in (queued, review, sent):
        run = repo.run(run_id)
        assert run.status is RunStatus.ABORTED and "kim" in (run.status_msg or "")
    assert repo.job(job_id).status is JobStatus.DONE
    marked = {
        r["run_id"]: r["aborted_at"]
        for r in db.execute(
            "SELECT run_id::text, aborted_at FROM ardp.orc_run WHERE job_id = %s", (job_id,)
        ).fetchall()
    }
    assert marked[sent] is not None, "보낸 run 에 취소 시각이 없다 — 좀비로 못 센다"
    assert marked[queued] is None and marked[review] is None


def test_a_cancelled_sent_run_still_counts_as_in_flight(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id, *_ = _job_with_three_runs(db, make_job, make_runs)
    stage = stage_of(*EXTRACTOR)
    assert external._in_flight(repo, stage, zombie_minutes=120) == 1

    external.cancel_job(repo, job_id)
    db.commit()

    assert external._in_flight(repo, stage, zombie_minutes=120) == 1, "취소하자마자 자리가 났다"
    assert external._in_flight(repo, stage) == 0


def test_a_late_callback_is_already_and_ends_the_zombie(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id, _, _, sent = _job_with_three_runs(db, make_job, make_runs)
    external.cancel_job(repo, job_id)
    db.commit()

    outcome, _ = repo.settle(sent, completed=True, output_uri="s3://ardp/x", max_attempt=3)
    assert outcome == "already"
    assert repo.late_callback_for_abort(sent, None) is not None
    db.commit()

    assert repo.run(sent).output_uri is None, "취소한 run 의 결과를 썼다"
    assert external._in_flight(repo, stage_of(*EXTRACTOR), zombie_minutes=120) == 0
    assert repo.late_callback_for_abort(sent, None) is None, "두 번째 콜백에서 또 정리했다"


@pytest.mark.parametrize("status", ["DRAFT", "DONE", "FAILED"])
def test_cancel_refuses_a_job_that_is_not_running(db, make_job, status) -> None:
    repo = Transitions(db)
    job_id = make_job("닫힌 Job", status=status)
    with pytest.raises(external.Refused) as caught:
        external.cancel_job(repo, job_id)
    assert caught.value.status == 409


def test_api_cancel(db, postgres_dsn, make_job, make_runs) -> None:
    job_id, *_ = _job_with_three_runs(db, make_job, make_runs)
    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )
    res = client.post(f"/jobs/{job_id}/cancel", headers={"X-Ardp-User": "lee"})
    assert res.status_code == 200, res.text
    assert res.json() == {"job_id": job_id, "aborted": 3, "job_status": "DONE"}
    assert client.post(f"/jobs/{job_id}/cancel").status_code == 409


def test_the_callback_of_a_cancelled_run_answers_200(db, postgres_dsn, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id, _, _, sent = _job_with_three_runs(db, make_job, make_runs)
    run = repo.run(sent)
    external.cancel_job(repo, job_id)
    db.commit()

    settings = _settings(postgres_dsn)
    client = TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))
    token = identity.callback_token(sent, settings.callback_secret, None)
    prefix = f"s3://ardp/job/{job_id}/{run.component_id}/{sent}/"
    res = client.post(
        f"/callback/{sent}?t={token}",
        json={"status": "COMPLETED", "output_uri": prefix + "late.json"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["outcome"] == "already"


# ── run 한 건 — 정지 · 재시도 ────────────────────────────────────────
#
#     ⑥ 정지 — 그 run 만 접힌다. 나머지는 그대로 돌고 Job 은 열려 있다
#     ⑦ 빼고 간다 — 마지막 열린 run 을 접으면 뒤의 배리어가 나머지 문서로 열린다
#     ⑧ 재시도 — 접은 run 에 새 시도. 닫힌 Job 은 다시 RUNNING
#     ⑨ 보낸 뒤 접은 run 은 늦은 콜백이 오기 전까지 재시도를 거절한다
#     ⑩ Job 당 1건인 단계의 run 은 거절한다
#     ⑪ 단계 재실행은 접은 run 을 건너뛴다

SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")
RELATION = ("ardp-domain-context-relation", "relation_analysis")


def test_cancel_run_folds_only_that_run(db, postgres_dsn, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id, queued, review, sent = _job_with_three_runs(db, make_job, make_runs)

    before = external.cancel_run(repo, _settings(postgres_dsn), queued, cancelled_by="kim")
    db.commit()

    assert before.status is RunStatus.REQUESTED
    folded = repo.run(queued)
    assert folded.status is RunStatus.ABORTED and "kim" in (folded.status_msg or "")
    assert repo.run(review).status is RunStatus.STANDBY
    assert repo.run(sent).status is RunStatus.RUNNING
    assert repo.job(job_id).status is JobStatus.RUNNING


def test_cancelling_the_last_open_run_opens_the_barrier_without_it(
    db, postgres_dsn, make_job, make_runs
) -> None:
    repo = Transitions(db)
    job_id = make_job("한 문서만 뺀다")
    kept = make_runs(
        job_id,
        *SEMANTIC,
        status="COMPLETED",
        output_uri="s3://ardp/job/1/5/kept/out.json",
        completed_at="now()",
    )
    dropped = make_runs(job_id, *SEMANTIC, status="RUNNING", requested_at="now()")
    db.commit()

    external.cancel_run(repo, _settings(postgres_dsn), dropped)
    db.commit()

    assert repo.job(job_id).status is JobStatus.RUNNING, "남은 문서가 있는데 Job 을 닫았다"
    opened = db.execute(
        "SELECT r.run_id::text AS run_id FROM ardp.orc_run r"
        " WHERE r.job_id = %s AND r.run_id NOT IN (%s, %s)",
        (job_id, kept, dropped),
    ).fetchall()
    assert len(opened) == 1, "배리어(제안 가져오기 → 관계 분석)가 안 열렸다"
    parents = {e.parent_run_id for e in repo.run_edges(opened[0]["run_id"])}
    assert parents == {kept}, "접은 문서가 다음 단계의 입력에 들어갔다"


def test_retry_run_revives_an_aborted_run_and_reopens_the_job(
    db, postgres_dsn, make_job, make_runs
) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = make_job("접었다 다시")
    run_id = make_runs(job_id, *EXTRACTOR, status="REQUESTED")
    db.commit()

    external.cancel_run(repo, settings, run_id)
    db.commit()
    assert repo.job(job_id).status is not JobStatus.RUNNING

    assert external.retry_run(repo, settings, run_id, reopened_by="lee") is False
    db.commit()

    revived = repo.run(run_id)
    assert (revived.attempt_seq, revived.status) == (2, RunStatus.REQUESTED)
    assert revived.reopened_by == "lee"
    assert repo.job(job_id).status is JobStatus.RUNNING

    with pytest.raises(external.Refused) as caught:
        external.retry_run(repo, settings, run_id)
    assert caught.value.status == 409, "열린 시도가 있는데 또 열었다"


def test_retry_run_waits_for_the_component_to_finish_a_sent_run(
    db, postgres_dsn, make_job, make_runs
) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = make_job("보낸 뒤 접었다")
    make_runs(job_id, *EXTRACTOR, status="REQUESTED")
    sent = make_runs(job_id, *EXTRACTOR, status="RUNNING", requested_at="now()")
    db.commit()
    external.cancel_run(repo, settings, sent)
    db.commit()

    with pytest.raises(external.Refused) as caught:
        external.retry_run(repo, settings, sent)
    assert caught.value.status == 409
    db.rollback()

    #: 늦은 콜백 — 컴포넌트가 일을 마쳤다. 이제 연다.
    repo.settle(sent, completed=True, output_uri="s3://ardp/x", max_attempt=3)
    assert repo.late_callback_for_abort(sent, None) is not None
    external.retry_run(repo, settings, sent)
    db.commit()
    assert (repo.run(sent).attempt_seq, repo.run(sent).status) == (2, RunStatus.REQUESTED)


def test_a_job_wide_run_is_handled_by_stage_not_by_run(
    db, postgres_dsn, make_job, make_runs
) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = make_job("묶음 단계")
    open_run = make_runs(job_id, *RELATION, status="RUNNING", run_type="n-file")
    other = make_job("묶음 단계 실패")
    failed = make_runs(other, *RELATION, status="FAILED", run_type="n-file")
    db.commit()

    for action, run_id in ((external.cancel_run, open_run), (external.retry_run, failed)):
        with pytest.raises(external.Refused) as caught:
            action(repo, settings, run_id)
        assert caught.value.status == 409
    assert repo.run(open_run).status is RunStatus.RUNNING

    with pytest.raises(external.Refused) as caught:
        external.cancel_run(repo, settings, "00000000-0000-0000-0000-999999999999")
    assert caught.value.status == 404
    with pytest.raises(external.Refused) as caught:
        external.retry_run(repo, settings, "uuid-가-아니다")
    assert caught.value.status == 404


def test_api_run_cancel_and_retry(db, postgres_dsn, make_job, make_runs) -> None:
    job_id, queued, _, sent = _job_with_three_runs(db, make_job, make_runs)
    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )

    res = client.post(f"/runs/{sent}/cancel", headers={"X-Ardp-User": "lee"})
    assert res.status_code == 200, res.text
    assert res.json() == {
        "run_id": sent,
        "job_id": job_id,
        "status": "ABORTED",
        "in_flight": True,
        "job_status": "RUNNING",
    }
    assert client.post(f"/runs/{sent}/cancel").status_code == 409
    assert client.post(f"/runs/{sent}/retry").status_code == 409, "컴포넌트가 아직 처리 중이다"

    assert client.post(f"/runs/{queued}/cancel").json()["in_flight"] is False
    res = client.post(f"/runs/{queued}/retry", headers={"X-Ardp-User": "lee"})
    assert res.status_code == 200, res.text
    assert res.json() == {
        "run_id": queued,
        "job_id": job_id,
        "attempt_seq": 2,
        "status": "REQUESTED",
        "held": False,
        "job_status": "RUNNING",
    }
    assert client.post("/runs/00000000-0000-0000-0000-999999999999/retry").status_code == 404
