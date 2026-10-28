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
