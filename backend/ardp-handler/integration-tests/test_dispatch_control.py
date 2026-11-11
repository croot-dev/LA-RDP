"""배치 제어 — 우선순위 · 보류 · 재실행 · 큐 조회 (ddl/012 · docs/design/0003).

정책이 «사는» 곳은 `Transitions.claim()` 하나다. 그래서 검사도 거기서 시작한다 —
「무엇을 먼저 집나 · 무엇은 안 집나」를 실제 Postgres 의 `FOR UPDATE SKIP LOCKED` 위에서 본다.
API 는 그 정책이 읽는 표를 사람이 고치는 문이고, 문이 표를 제대로 고치는지를 뒤에 본다.

    ① 우선순위 — 높은 Job 이 먼저, 같으면 created_at 순. 바꾸면 다음 선점부터
    ② 보류(단계) — 그 Job 의 그 모듈만 건너뛴다. 다른 모듈 · 다른 Job 은 집힌다
    ③ 보류(전체) — 모든 모듈을 건너뛴다. pending() 도 같이 본다
    ④ 보류 중 콜백 — 다음 단계 run 은 열리되 그 단계가 보류면 집히지 않는다
    ⑤ 전송 직전 확인 — 선점 뒤 걸린 보류는 보내지 않고 선점만 푼다 (시도로 안 센다)
    ⑥ 재실행 — FAILED 만 새 시도, COMPLETED · ABORTED 는 손대지 않는다. 두 번째는 0
    ⑦ 재실행의 기록 — API 가 연 시도는 reopened_by, 백필이 연 시도는 backfill_engine_run_id
    ⑧ 큐 조회 — waiting + claimed + held = REQUESTED. waiting 은 곧이어 집히는 수와 같다
"""

from __future__ import annotations

import pytest
from ardp_handler import identity
from ardp_handler.adapters.component import Transient
from ardp_handler.adapters.transitions import Transitions
from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import assets, external
from ardp_handler.stages.runner import run_stage
from ardp_handler.stages.table import stage_of
from ardp_handler.state import JobStatus, RunStatus, RunType
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
STALE = 30


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        max_attempt_count=3,
        _env_file=None,
    )


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    return TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )


def _module(repo: Transitions, component_nm: str, module_nm: str):
    module = repo.module(component_nm, module_nm)
    assert module is not None
    return module


def _queued(repo: Transitions, job_id: int, component_nm: str, module_nm: str, names: list[str]):
    """그 단계에 REQUESTED run 을 놓는다 — 대기열에 들어간 상태."""
    module = _module(repo, component_nm, module_nm)
    ids = []
    for name in names:
        input_uri = f"s3://ardp/job/{job_id}/src/{name}.pdf"
        run_id = identity.run_id(job_id, module.module_id, None, input_uri)
        assert repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=module.module_id,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            status=RunStatus.REQUESTED,
        )
        ids.append(run_id)
    return ids


def _claim(repo: Transitions, component_nm: str, module_nm: str, limit: int = 100) -> list[str]:
    module = _module(repo, component_nm, module_nm)
    return [r.run_id for r in repo.claim(module, limit=limit, stale_minutes=STALE)]


def _job(repo: Transitions, title: str, *, priority: int = 0) -> int:
    job_id = repo.create_job(title=title, parameters={}, priority=priority)
    assert repo.start_job(job_id)
    return job_id


# ── ① 우선순위 ──────────────────────────────────────────────────────


def test_a_higher_priority_job_is_claimed_first(db) -> None:
    repo = Transitions(db)
    low = _job(repo, "낮음", priority=0)
    high = _job(repo, "높음", priority=10)
    (low_run,) = _queued(repo, low, *CONNECTOR, ["a"])  # 먼저 만들어졌다
    (high_run,) = _queued(repo, high, *CONNECTOR, ["b"])
    db.commit()

    assert _claim(repo, *CONNECTOR, limit=1) == [high_run], (
        "우선순위가 높은 Job 이 먼저 집혀야 한다"
    )
    assert _claim(repo, *CONNECTOR, limit=1) == [low_run]


def test_equal_priority_falls_back_to_created_at(db) -> None:
    repo = Transitions(db)
    first = _job(repo, "먼저")
    second = _job(repo, "나중")
    (a,) = _queued(repo, first, *CONNECTOR, ["a"])
    (b,) = _queued(repo, second, *CONNECTOR, ["b"])
    db.commit()

    assert _claim(repo, *CONNECTOR) == [a, b]


def test_changing_priority_takes_effect_on_the_next_claim(db, client) -> None:
    repo = Transitions(db)
    old = _job(repo, "옛것")
    new = _job(repo, "새것")
    (old_run,) = _queued(repo, old, *CONNECTOR, ["a"])
    (new_run,) = _queued(repo, new, *CONNECTOR, ["b"])
    db.commit()

    body = client.put(f"/jobs/{new}/priority", json={"priority": 5}).json()
    assert body == {"job_id": new, "priority": 5, "previous": 0}

    assert _claim(repo, *CONNECTOR) == [new_run, old_run]


def test_priority_is_refused_out_of_range_and_on_a_finished_job(db, client, make_job) -> None:
    repo = Transitions(db)
    running = _job(repo, "돈다")
    done = make_job("끝남", status="DONE")
    db.commit()

    assert client.put(f"/jobs/{running}/priority", json={"priority": 101}).status_code == 422
    assert client.put(f"/jobs/{done}/priority", json={"priority": 1}).status_code == 409
    assert client.put("/jobs/999999/priority", json={"priority": 1}).status_code == 404


# ── ② ③ 보류 ─────────────────────────────────────────────────────────


def test_a_stage_hold_skips_only_that_module_of_that_job(db) -> None:
    repo = Transitions(db)
    held = _job(repo, "보류")
    other = _job(repo, "다른 Job")
    (held_ingest,) = _queued(repo, held, *CONNECTOR, ["a"])
    (held_extract,) = _queued(repo, held, *EXTRACTOR, ["a"])
    (other_ingest,) = _queued(repo, other, *CONNECTOR, ["b"])
    assert repo.hold(held, _module(repo, *CONNECTOR).module_id, held_by="sslee", reason="시험")
    assert repo.hold(held, _module(repo, *CONNECTOR).module_id) is False, "두 번 걸면 False"
    db.commit()

    assert _claim(repo, *CONNECTOR) == [other_ingest], "보류된 Job 의 그 모듈만 빠져야 한다"
    assert _claim(repo, *EXTRACTOR) == [held_extract], "다른 모듈은 집힌다"
    assert repo.run(held_ingest).status is RunStatus.REQUESTED


def test_a_job_hold_skips_every_module_and_pending_agrees(db) -> None:
    repo = Transitions(db)
    job_id = _job(repo, "전체 보류")
    _queued(repo, job_id, *CONNECTOR, ["a"])
    _queued(repo, job_id, *EXTRACTOR, ["a"])
    assert repo.hold(job_id, None)
    db.commit()

    for stage in (CONNECTOR, EXTRACTOR):
        module = _module(repo, *stage)
        assert _claim(repo, *stage) == []
        assert repo.pending(module.module_id, stale_minutes=STALE) is False, (
            "보류만 남은 큐에서 센서가 빈 런을 띄우면 안 된다"
        )

    assert repo.release_hold(job_id, None) == 1
    db.commit()
    assert repo.pending(_module(repo, *CONNECTOR).module_id, stale_minutes=STALE) is True
    assert len(_claim(repo, *CONNECTOR)) == 1


def test_hold_api_translates_the_screen_stage_to_modules(db, client) -> None:
    repo = Transitions(db)
    job_id = _job(repo, "화면 어휘")
    db.commit()

    made = client.post(
        f"/jobs/{job_id}/holds",
        json={"stage_id": "package", "reason": "봉인 보류"},
        headers={"X-Ardp-User": "sslee"},
    )
    assert made.status_code == 201
    assert [h["stage_id"] for h in made.json()["holds"]] == ["package"], (
        "두 모듈이 한 칸으로 접힌다"
    )
    assert {h.module_id for h in repo.holds(job_id)} == {
        _module(repo, "ardp-packager", "bundling").module_id,
        _module(repo, "ardp-packager", "publishing").module_id,
    }
    assert made.json()["holds"][0]["held_by"] == "sslee"

    #: 상세는 그 칸에 held 를 단다. 다른 칸은 아니다.
    stages = {s["id"]: s["held"] for s in client.get(f"/jobs/{job_id}/details").json()["stages"]}
    assert stages == {
        "ingest": False,
        "extract": False,
        "semantic": False,
        "relation": False,
        "package": True,
    }
    cell = client.get(f"/jobs/{job_id}/steps/package/pipeline").json()
    assert cell["held"] is True
    assert client.get(f"/jobs/{job_id}").json()["holds"][0]["stage_id"] == "package"
    row = next(r for r in client.get("/jobs").json()["items"] if r["job_id"] == job_id)
    assert row["held"] is True and row["priority"] == 0

    released = client.delete(f"/jobs/{job_id}/holds/package")
    assert released.status_code == 200 and released.json()["holds"] == []
    assert repo.holds(job_id) == []


def test_hold_api_refuses_what_it_cannot_hold(db, client, make_job) -> None:
    repo = Transitions(db)
    running = _job(repo, "돈다")
    draft = make_job("초안", status="DRAFT")
    db.commit()

    assert client.post(f"/jobs/{running}/holds", json={"stage_id": "nope"}).status_code == 404
    assert client.post(f"/jobs/{draft}/holds", json={"stage_id": None}).status_code == 409
    assert client.delete(f"/jobs/{running}/holds/nope").status_code == 404


# ── ④ 보류 중 콜백 ───────────────────────────────────────────────────


def test_a_callback_during_a_hold_opens_the_next_run_but_it_is_not_claimed(
    db, postgres_dsn
) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _job(repo, "보류 중 콜백")
    module = _module(repo, *CONNECTOR)
    input_uri = f"s3://ardp/job/{job_id}/src/a.pdf"
    run_id = identity.run_id(job_id, module.module_id, None, input_uri)
    assert repo.open_run(
        run_id=run_id,
        job_id=job_id,
        module_id=module.module_id,
        run_type=RunType.ONE_FILE,
        input_uri=input_uri,
        status=RunStatus.RUNNING,
    )
    assert repo.hold(job_id, _module(repo, *EXTRACTOR).module_id)
    db.commit()

    #: 처리 중이던 수집이 끝난다 — 보류는 이것을 세우지 않는다.
    outcome, settled = repo.settle(
        run_id, completed=True, output_uri=f"s3://ardp/job/{job_id}/3/{run_id}/a.pdf", max_attempt=3
    )
    assert outcome == "completed"
    external.close_run(repo, settings, settled, completed=True)
    repo.commit()

    (child,) = repo.stage_runs(job_id, _module(repo, *EXTRACTOR).module_id)
    assert child.status is RunStatus.REQUESTED, "다음 단계 run 은 열린다"
    assert _claim(repo, *EXTRACTOR) == [], "그러나 그 단계가 보류라 집히지 않는다"
    assert repo.job(job_id).status is JobStatus.RUNNING, "보류는 Job 상태가 아니다"


# ── ⑤ 전송 직전 확인 ─────────────────────────────────────────────────


def test_a_hold_placed_after_the_claim_stops_the_send(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _job(repo, "선점 뒤 보류")
    (run_id,) = _queued(repo, job_id, *EXTRACTOR, ["a"])
    db.commit()

    module = _module(repo, *EXTRACTOR)
    batch = repo.claim(module, limit=10, stale_minutes=STALE)
    assert [r.run_id for r in batch] == [run_id]
    #: 선점과 전송 사이 — 사람이 보류를 건다.
    assert repo.hold(job_id, None)
    repo.commit()

    class _Client:
        sent: list = []

        def execute(self, request, *, run):
            self.sent.append(request)

    #: 넷째 인자는 판(gov.json)을 놓는 저장소다 — 추출 단계는 판을 쓰지 않는다.
    work = external._sender(repo, _Client(), settings, stage_of(*EXTRACTOR), None)
    outcomes = list(work(batch))
    assert _Client.sent == [], "보류된 건은 컨테이너로 나가면 안 된다"
    assert isinstance(outcomes[0][1], Transient), "고장이 아니라 일시 신호 — 시도로 안 센다"

    result = run_stage(
        stage_of(*EXTRACTOR), repo, lambda b: outcomes, batch=batch, on_closed=lambda r: None
    )
    assert (result.skipped, result.failed, result.succeeded) == (1, 0, 0)
    after = repo.run(run_id)
    assert (after.status, after.attempt_seq) == (RunStatus.REQUESTED, 1)
    assert after.requested_at is None, "선점이 풀려 다음 주기에 다시 집힌다"


# ── ⑥ ⑦ 재실행 ─────────────────────────────────────────────────────


def _failed_and_completed(repo: Transitions, job_id: int, failed: int, completed: int) -> list[str]:
    module = _module(repo, *EXTRACTOR)
    ids = []
    for i in range(failed + completed):
        input_uri = f"s3://ardp/job/{job_id}/src/{i}.pdf"
        run_id = identity.run_id(job_id, module.module_id, None, input_uri)
        assert repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=module.module_id,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            status=RunStatus.RUNNING,
        )
        if i < failed:
            for seq in (1, 2):
                assert repo.fail(run_id, status_msg="EOF", max_attempt=3, attempt_seq=seq) is False
                repo.mark_running(run_id, attempt_seq=seq + 1)
            assert repo.fail(run_id, status_msg="EOF", max_attempt=3, attempt_seq=3) is True
        else:
            repo.settle(
                run_id,
                completed=True,
                output_uri=f"s3://ardp/job/{job_id}/4/{run_id}/d.json",
                max_attempt=3,
            )
        ids.append(run_id)
    return ids


def test_retry_reopens_only_the_failed_runs(db, client) -> None:
    repo = Transitions(db)
    job_id = _job(repo, "재실행")
    ids = _failed_and_completed(repo, job_id, failed=3, completed=10)
    #: 전부 실패해 닫힌 Job — 재개하면 다시 RUNNING 이 되어야 settle_job 이 나중에 닫는다.
    db.execute("UPDATE ardp.orc_job SET status = 'FAILED' WHERE job_id = %s", (job_id,))
    db.commit()

    body = client.post(
        f"/jobs/{job_id}/steps/extract/retry", headers={"X-Ardp-User": "sslee"}
    ).json()
    assert body == {
        "job_id": job_id,
        "stage_id": "extract",
        "reopened": 3,
        "opened": 0,
        "skipped": 10,
        "held": False,
        "job_status": "RUNNING",
    }
    for run_id in ids[:3]:
        revived = repo.run(run_id)
        assert (revived.attempt_seq, revived.status) == (4, RunStatus.REQUESTED)
        assert revived.reopened_by == "sslee"
        assert revived.backfill_engine_run_id is None, "API 가 연 시도는 백필이 아니다"
    for run_id in ids[3:]:
        assert repo.run(run_id).attempt_seq == 1, "성공한 run 은 손대지 않는다"

    #: 두 번째는 열린 시도가 있어 아무것도 안 연다.
    again = client.post(f"/jobs/{job_id}/steps/extract/retry").json()
    assert (again["reopened"], again["skipped"]) == (0, 13)


def test_retry_reports_a_hold_on_that_stage(db, client) -> None:
    repo = Transitions(db)
    job_id = _job(repo, "보류 중 재실행")
    _failed_and_completed(repo, job_id, failed=1, completed=0)
    assert repo.hold(job_id, _module(repo, *EXTRACTOR).module_id)
    db.commit()

    body = client.post(f"/jobs/{job_id}/steps/extract/retry").json()
    assert (body["reopened"], body["held"]) == (1, True)
    assert _claim(repo, *EXTRACTOR) == [], "열렸지만 보류라 집히지 않는다"


def test_retry_skips_an_aborted_run_and_refuses_a_draft_job(
    db, client, make_job, make_runs
) -> None:
    repo = Transitions(db)
    aborted = _job(repo, "접은 run 이 있는 Job")
    folded = make_runs(aborted, *EXTRACTOR, status="ABORTED")
    failed = make_runs(aborted, *EXTRACTOR, status="FAILED")
    draft = make_job("초안", status="DRAFT")
    db.commit()

    #: 접은 run 은 빼고 간다 — 단계 재실행을 막지도, 같이 되살아나지도 않는다.
    body = client.post(f"/jobs/{aborted}/steps/extract/retry").json()
    assert (body["reopened"], body["skipped"]) == (1, 1)
    assert repo.run(folded).status is RunStatus.ABORTED
    assert repo.run(failed).status is RunStatus.REQUESTED
    assert client.post(f"/jobs/{draft}/steps/extract/retry").status_code == 409
    assert client.post(f"/jobs/{draft}/steps/nope/retry").status_code == 404


def test_backfill_and_api_share_one_reopen_and_record_who_opened(
    db, postgres_dsn, monkeypatch
) -> None:
    """백필(`assets.resume_stage`)과 API 는 같은 `external.reopen_stage` 를 지난다.

    다른 것은 기록뿐이다.
    """
    repo = Transitions(db)
    job_id = _job(repo, "누가 열었나")
    (run_id,) = _failed_and_completed(repo, job_id, failed=1, completed=0)
    db.commit()

    monkeypatch.setattr(assets, "OrchestratorSettings", lambda: _settings(postgres_dsn))
    assert assets.resume_stage(*EXTRACTOR, job_id=job_id, backfill_engine_run_id="bf-9") == []
    revived = repo.run(run_id)
    assert (revived.attempt_seq, revived.backfill_engine_run_id, revived.reopened_by) == (
        4,
        "bf-9",
        None,
    )


# ── ⑧ 큐 조회 ───────────────────────────────────────────────────────


def test_queue_counts_partition_the_requested_rows(db, client) -> None:
    repo = Transitions(db)
    free = _job(repo, "대기")
    held = _job(repo, "보류")
    _queued(repo, free, *EXTRACTOR, ["a", "b", "c"])
    (claimed,) = _queued(repo, free, *EXTRACTOR, ["d"])
    _queued(repo, held, *EXTRACTOR, ["e", "f"])
    assert repo.hold(held, None)
    db.commit()
    #: 한 건은 방금 선점됐다 — REQUESTED 인데 집을 수 없다.
    db.execute("UPDATE ardp.orc_run SET requested_at = now() WHERE run_id = %s", (claimed,))
    db.commit()

    queues = {q["stage_id"]: q for q in client.get("/queues").json()["queues"]}
    assert set(queues) >= {"ingest", "extract", "semantic", "relation"}
    extract = queues["extract"]
    assert extract["counts"] == {
        "waiting": 3,
        "claimed": 1,
        "held": 2,
        "running": 0,
        "failed_1h": 0,
    }
    assert extract["next"] == [{"job_id": free, "title": "대기", "priority": 0, "waiting": 3}]
    assert extract["module_nm"] == "main" and extract["limit"] > 0

    assert len(_claim(repo, *EXTRACTOR)) == 3, "waiting 은 곧이어 집히는 수와 같다"


def test_queues_list_bundling_and_publishing_separately(client) -> None:
    rows = [(q["stage_id"], q["module_nm"]) for q in client.get("/queues").json()["queues"]]
    assert ("package", "bundling") in rows and ("package", "publishing") in rows
