"""칸별 사용자 검토 (ddl/023).

등록 때 고른 칸 앞에서 run 이 검수 대기로 서는지, 칸 전체와 run 단위로 승인 · 반려가 되는지를
실제 Postgres 로 본다. 센서 · 컴포넌트 · 콜백은 `_drive` 가 대신한다.

    ① 의미 분석 검토 — 추출이 끝난 문서가 STANDBY 로 서고 Job 도 STANDBY
    ② run 단위 — 고른 문서만 승인 · 반려. 반려한 문서는 빼고 나머지로 끝까지 간다
    ③ 패키징 검토 — 봉인 앞에서 한 번만 멈춘다
    ④ 거절 — 첫 칸 · 모르는 칸 · 검수 대기가 아닌 run
    ⑤ API — 등록 본문 검증 · 설정 변경 · 조회 · 재시작 상속
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from ardp_handler import identity
from ardp_handler.adapters.transitions import Transitions
from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.stages.table import PIPELINE, PROPOSALS
from ardp_handler.state import JobStatus, RunStatus, RunType
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")
RELATION = ("ardp-domain-context-relation", "relation_analysis")
BUNDLING = ("ardp-packager", "bundling")
PUBLISHING = ("ardp-packager", "publishing")

#: 제안 가져오기의 콜백 — 새 후보가 없으면 관계 분석은 검수 대기 없이 열린다 (GV-IF-002).
NO_NEW_CANDIDATES = '{"created": 0}'


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://handler.test:3071",
        callback_secret="s",
        max_attempt_count=3,
        _env_file=None,
    )


def _module_id(repo: Transitions, pair: tuple[str, str]) -> int:
    module = repo.module(*pair)
    assert module is not None
    return module.module_id


def _all_modules(repo: Transitions) -> list[int]:
    return [_module_id(repo, (s.component_nm, s.module_nm)) for s in (*PIPELINE, PROPOSALS)]


def _drive(repo: Transitions, settings: OrchestratorSettings, job_id: int) -> None:
    """큐에 있는 run 을 전부 성공시킨다 — 센서 · 컴포넌트 · 콜백의 대역."""
    for _ in range(20):
        queued = repo.runs_in_status(job_id, _all_modules(repo), RunStatus.REQUESTED)
        if not queued:
            return
        for run in queued:
            outcome, settled = repo.settle(
                run.run_id,
                completed=True,
                output_uri=f"s3://ardp/job/{job_id}/{run.component_id}/{run.run_id}/out.json",
                status_msg=NO_NEW_CANDIDATES if run.module_nm == PROPOSALS.module_nm else None,
                max_attempt=3,
            )
            assert outcome == "completed" and settled is not None
            external.close_run(repo, settings, settled, completed=True)


def _started_job(
    repo: Transitions,
    settings: OrchestratorSettings,
    make_connection,
    names: list[str],
    review_stages: list[str],
) -> int:
    """검토 칸을 골라 등록하고 시작해, 멈출 때까지 돌린 Job."""
    job_id = repo.create_job(title="검토", parameters={}, review_stages=review_stages)
    make_connection(job_id, nm="목적지", direction_type="destination")
    #: 재시작(`rerun`)은 1단계 run 의 접속 정보 사본을 따라 대상을 복사한다 — 원천이 있어야 한다.
    source = make_connection(job_id, nm="원천")
    connector = _module_id(repo, CONNECTOR)
    for name in names:
        input_uri = f"/incoming/{name}.pdf"
        run_id = identity.run_id(job_id, connector, source, input_uri)
        assert repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=connector,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            job_connection_id=source,
            status=RunStatus.REQUESTED,
            doc_id=run_id,
        )
    assert repo.start_job(job_id)
    _drive(repo, settings, job_id)
    repo.commit()
    return job_id


def _statuses(repo: Transitions, job_id: int, pair: tuple[str, str]) -> list[RunStatus]:
    return sorted(
        (r.status for r in repo.stage_runs(job_id, _module_id(repo, pair))), key=lambda s: s.value
    )


# ── ① · ② 의미 분석 검토 ─────────────────────────────────────────────


def test_review_on_semantic_holds_every_document_after_extraction(
    db, postgres_dsn, make_connection
):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _started_job(repo, settings, make_connection, ["a", "b"], ["semantic"])

    assert _statuses(repo, job_id, EXTRACTOR) == [RunStatus.COMPLETED] * 2
    assert _statuses(repo, job_id, SEMANTIC) == [RunStatus.STANDBY] * 2
    assert repo.job(job_id).status is JobStatus.STANDBY

    assert external.approve_stage(repo, job_id, "semantic") == 2
    _drive(repo, settings, job_id)
    assert repo.job(job_id).status is JobStatus.DONE
    assert _statuses(repo, job_id, PUBLISHING) == [RunStatus.COMPLETED]


def test_review_by_run_approves_one_and_rejects_the_other(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _started_job(repo, settings, make_connection, ["a", "b"], ["semantic"])
    first, second = repo.stage_runs(job_id, _module_id(repo, SEMANTIC))

    assert external.approve_stage(repo, job_id, "semantic", run_ids=[str(first.run_id)]) == 1
    assert external.standby_count(repo, job_id, "semantic") == 1
    _drive(repo, settings, job_id)
    assert _statuses(repo, job_id, RELATION) == [], "검수 대기 문서가 남았는데 관계 분석을 열었다"
    assert repo.job(job_id).status is JobStatus.STANDBY

    rejected = external.reject_stage(
        repo, settings, job_id, "semantic", run_ids=[str(second.run_id)]
    )
    assert rejected == 1
    _drive(repo, settings, job_id)
    assert _statuses(repo, job_id, SEMANTIC) == [RunStatus.ABORTED, RunStatus.COMPLETED]
    assert _statuses(repo, job_id, RELATION) == [RunStatus.COMPLETED], "나머지 문서로 안 이어졌다"
    assert repo.job(job_id).status is JobStatus.DONE


# ── ③ 패키징 검토 ────────────────────────────────────────────────────


def test_review_on_package_stops_once_before_bundling(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _started_job(repo, settings, make_connection, ["a"], ["package"])

    assert _statuses(repo, job_id, BUNDLING) == [RunStatus.STANDBY]
    assert repo.job(job_id).status is JobStatus.STANDBY

    assert external.approve_stage(repo, job_id, "package") == 1
    _drive(repo, settings, job_id)
    assert _statuses(repo, job_id, PUBLISHING) == [RunStatus.COMPLETED], "발행에서 또 멈췄다"
    assert repo.job(job_id).status is JobStatus.DONE


# ── ④ 거절 ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(("stage_id", "status"), [("ingest", 422), ("nowhere", 404)])
def test_set_review_refuses_a_stage_without_a_previous_result(
    db, postgres_dsn, make_connection, stage_id, status
):
    repo = Transitions(db)
    job_id = repo.create_job(title="등록만", parameters={})
    with pytest.raises(external.Refused) as caught:
        external.set_review(repo, job_id, stage_id, on=True)
    assert caught.value.status == status
    assert repo.job(job_id).review_stages == ()


def test_review_by_run_refuses_a_run_that_is_not_waiting(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _started_job(repo, settings, make_connection, ["a"], ["semantic"])
    (waiting,) = repo.stage_runs(job_id, _module_id(repo, SEMANTIC))

    with pytest.raises(external.Refused) as caught:
        external.reject_stage(
            repo, settings, job_id, "semantic", run_ids=[str(waiting.run_id), str(uuid4())]
        )
    assert caught.value.status == 409
    assert _statuses(repo, job_id, SEMANTIC) == [RunStatus.STANDBY], "거절했는데 접었다"


def test_set_review_while_running_moves_the_queue(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _started_job(repo, settings, make_connection, ["a"], ["semantic"])

    assert external.set_review(repo, job_id, "semantic", on=False) == ()
    assert _statuses(repo, job_id, SEMANTIC) == [RunStatus.STANDBY], "끄기가 대기 run 을 풀었다"
    external.approve_stage(repo, job_id, "semantic")
    assert external.set_review(repo, job_id, "semantic", on=True) == ("semantic",)
    assert _statuses(repo, job_id, SEMANTIC) == [RunStatus.STANDBY], "대기열을 안 옮겼다"
    assert repo.job(job_id).status is JobStatus.STANDBY


# ── ⑤ API ────────────────────────────────────────────────────────────


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    return TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )


@pytest.mark.parametrize("stages", [["ingest"], ["nowhere"]])
def test_api_registration_refuses_unreviewable_stages(client, stages):
    res = client.post(
        "/jobs",
        json={
            "job_name": "검토",
            "scan_ids": [1],
            "destination_connection_id": 1,
            "review_stages": stages,
        },
    )
    assert res.status_code == 422, res.text


def test_api_review_setting_approval_and_rerun_inheritance(
    db, postgres_dsn, make_connection, client
):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _started_job(repo, settings, make_connection, ["a", "b"], ["semantic"])

    detail = client.get(f"/jobs/{job_id}").json()
    assert detail["review_stages"] == ["semantic"] and detail["status"] == "STANDBY"
    cells = {c["id"]: c for c in client.get(f"/jobs/{job_id}/details").json()["stages"]}
    assert cells["semantic"]["review"] is True and cells["extract"]["review"] is False

    put = client.put(f"/jobs/{job_id}/steps/package/review", json={"on": True})
    assert put.status_code == 200, put.text
    assert put.json()["review_stages"] == ["semantic", "package"]
    assert client.put(f"/jobs/{job_id}/steps/ingest/review", json={"on": True}).status_code == 422

    first, _ = repo.stage_runs(job_id, _module_id(repo, SEMANTIC))
    one = client.post(
        f"/jobs/{job_id}/steps/semantic/approve", json={"run_ids": [str(first.run_id)]}
    )
    assert one.status_code == 200, one.text
    assert one.json()["moved"] == 1 and one.json()["remaining"] == 1

    rest = client.post(f"/jobs/{job_id}/steps/semantic/approve")
    assert rest.status_code == 200, rest.text
    assert rest.json()["moved"] == 1 and rest.json()["remaining"] == 0

    _drive(repo, settings, job_id)
    repo.commit()
    assert client.post(f"/jobs/{job_id}/steps/package/approve").status_code == 200
    _drive(repo, settings, job_id)
    repo.commit()
    assert client.get(f"/jobs/{job_id}").json()["status"] == "DONE"

    rerun = client.post(f"/jobs/{job_id}/rerun")
    assert rerun.status_code == 201, rerun.text
    inherited = client.get(f"/jobs/{rerun.json()['job_id']}").json()["review_stages"]
    assert inherited == ["semantic", "package"], "재시작이 검토 칸을 물려주지 않았다"
