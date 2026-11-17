"""범위 재수행 · 칸 standby · 검수 대기 (ddl/019 · docs/design/0008 §3).

같은 run_id 에 시도만 올리는지, 범위 끝에서 멈추는지, pass 칸이 컴포넌트 없이 기존 결과를
채택하는지, hold 칸이 검수 대기로 서는지를 실제 Postgres 로 본다. 센서 · 컴포넌트 · 콜백은
`_drive` 가 대신한다 — 큐(`REQUESTED`)에 있는 것을 전부 성공 콜백으로 정산한다.

    ① 범위 재수행 — from 칸만 새 시도로 열고, 이어 달리다 to 칸에서 멈춘다. 뒤쪽 결과는 그대로
    ② 덮어쓰기 — run_id 는 같고 attempt_seq 만 오른다. 재시도 예산(retry_limit)을 새로 받는다
    ③ 거절 — 등록만 된 Job · 처리 중인 단계 · 앞 칸 결과 없음 · 모르는 칸 · from > to
    ④ pass — 추출을 부르지 않고 지난 결과를 채택(COMPLETED, PASSED ←)해 의미 분석까지 간다
    ⑤ pass 검사 — 채택할 결과가 없는 문서가 있으면 켜기를 거절한다
    ⑥ hold — 관계 분석이 STANDBY 로 서고 Job 도 STANDBY. 승인하면 큐로, 반려하면 DONE
    ⑦ 전송 직전 — 선점 뒤 검수 대기로 바뀐 건은 보내지 않는다
    ⑧ API — 경로 · 응답 · STANDBY Job 삭제 409
    ⑨ 검수 대기 중 재수행 — 대기 칸 앞까지만 돌고, 승인하면 원래 진행을 끝까지 잇는다
"""

from __future__ import annotations

import pytest
from ardp_handler import identity
from ardp_handler.adapters.transitions import PASSED_PREFIX, Transitions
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


#: 제안 가져오기의 콜백 — 새 후보가 없으면 관계 분석은 검수 대기 없이 열린다 (GV-IF-002).
NO_NEW_CANDIDATES = '{"created": 0}'


def _drive(repo: Transitions, settings: OrchestratorSettings, job_id: int) -> int:
    """큐에 있는 run 을 전부 성공시킨다 — 센서 · 컴포넌트 · 콜백의 대역. 정산한 수."""
    done = 0
    for _ in range(20):
        queued = repo.runs_in_status(job_id, _all_modules(repo), RunStatus.REQUESTED)
        if not queued:
            break
        for run in queued:
            output = f"s3://ardp/job/{job_id}/{run.component_id}/{run.run_id}/out.json"
            outcome, settled = repo.settle(
                run.run_id,
                completed=True,
                output_uri=output,
                status_msg=NO_NEW_CANDIDATES if run.module_nm == PROPOSALS.module_nm else None,
                max_attempt=3,
            )
            assert outcome == "completed" and settled is not None
            external.close_run(repo, settings, settled, completed=True)
            done += 1
    return done


def _finished_job(
    repo: Transitions, settings: OrchestratorSettings, make_connection, names: list[str]
) -> int:
    """수집부터 발행까지 한 번 다 돈 Job — 범위 재수행의 출발점."""
    job_id = repo.create_job(title="재수행 대상", parameters={})
    make_connection(job_id, nm="목적지", direction_type="destination")
    connector = _module_id(repo, CONNECTOR)
    for name in names:
        input_uri = f"/incoming/{name}.pdf"
        run_id = identity.run_id(job_id, connector, None, input_uri)
        assert repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=connector,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            status=RunStatus.REQUESTED,
            doc_id=run_id,
        )
    assert repo.start_job(job_id)
    _drive(repo, settings, job_id)
    repo.commit()
    job = repo.job(job_id)
    assert job is not None and job.status is JobStatus.DONE, job.status_msg
    return job_id


def _attempts(repo: Transitions, job_id: int, pair: tuple[str, str]) -> list[int]:
    return sorted(r.attempt_seq for r in repo.stage_runs(job_id, _module_id(repo, pair)))


# ── ① ② 범위 재수행 · 덮어쓰기 ───────────────────────────────────────


def test_rerun_range_stops_at_to_and_leaves_later_stages(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a", "b"])

    started = external.rerun_range(
        repo, settings, job_id, from_stage="extract", to_stage="semantic"
    )
    assert started.reopened == 2 and started.skipped == 0
    _drive(repo, settings, job_id)
    repo.commit()

    assert _attempts(repo, job_id, CONNECTOR) == [1, 1], "범위 앞쪽(수집)을 건드렸다"
    assert _attempts(repo, job_id, EXTRACTOR) == [2, 2]
    assert _attempts(repo, job_id, SEMANTIC) == [2, 2]
    assert _attempts(repo, job_id, RELATION) == [1], "to(semantic) 를 넘어 관계 분석을 다시 열었다"
    assert _attempts(repo, job_id, BUNDLING) == [1]
    job = repo.job(job_id)
    assert job is not None and job.status is JobStatus.DONE
    assert job.rerun_to_stage == "semantic" and job.rerun_started_at is not None


def test_rerun_reuses_run_id_and_renews_the_retry_budget(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    (before,) = repo.stage_runs(job_id, _module_id(repo, EXTRACTOR))

    external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="extract")
    (after,) = repo.stage_runs(job_id, _module_id(repo, EXTRACTOR))

    assert after.run_id == before.run_id, "덮어쓰기인데 run_id 가 바뀌었다 — 산출물 자리가 달라진다"
    assert after.attempt_seq == before.attempt_seq + 1
    assert after.status is RunStatus.REQUESTED
    assert after.retry_limit == after.attempt_seq + settings.max_attempt_count - 1


def test_rerun_of_the_whole_range_reaches_publishing(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a", "b"])

    external.rerun_range(repo, settings, job_id, from_stage="relation", to_stage="package")
    _drive(repo, settings, job_id)
    repo.commit()

    assert _attempts(repo, job_id, SEMANTIC) == [1, 1]
    assert _attempts(repo, job_id, RELATION) == [2]
    assert _attempts(repo, job_id, BUNDLING) == [2]
    assert _attempts(repo, job_id, PUBLISHING) == [2]
    assert repo.job(job_id).status is JobStatus.DONE


def test_rerun_can_run_twice_in_a_row(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])

    external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="extract")
    _drive(repo, settings, job_id)
    external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="semantic")
    _drive(repo, settings, job_id)
    repo.commit()

    assert _attempts(repo, job_id, EXTRACTOR) == [3]
    assert _attempts(repo, job_id, SEMANTIC) == [2]
    assert repo.job(job_id).rerun_to_stage == "semantic"


# ── ③ 거절 ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("from_stage", "to_stage", "status"),
    [("bogus", "package", 422), ("semantic", "extract", 422)],
)
def test_rerun_rejects_bad_ranges(db, postgres_dsn, make_connection, from_stage, to_stage, status):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    with pytest.raises(external.Refused) as caught:
        external.rerun_range(repo, settings, job_id, from_stage=from_stage, to_stage=to_stage)
    assert caught.value.status == status


def test_rerun_refuses_a_draft_job(db, postgres_dsn):
    repo = Transitions(db)
    job_id = repo.create_job(title="등록만", parameters={})
    with pytest.raises(external.Refused) as caught:
        external.rerun_range(
            repo, _settings(postgres_dsn), job_id, from_stage="ingest", to_stage="extract"
        )
    assert caught.value.status == 409


def test_rerun_refuses_when_the_previous_stage_has_no_result(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    db.execute(
        "UPDATE ardp.orc_run SET status = 'FAILED' WHERE job_id = %s AND module_id = %s",
        (job_id, _module_id(repo, EXTRACTOR)),
    )
    with pytest.raises(external.Refused) as caught:
        external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="semantic")
    assert caught.value.status == 409
    assert caught.value.extra.get("needs") == "extract"
    assert repo.job(job_id).rerun_to_stage is None, "거절했는데 Job 이 바뀌었다"


def test_rerun_refuses_a_running_job(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="extract")
    with pytest.raises(external.Refused) as caught:
        external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="extract")
    assert caught.value.status == 409


def _running_after_semantic(repo, settings, make_connection):
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    semantic = repo.stage_runs(job_id, _module_id(repo, SEMANTIC))[0]
    proposal = repo.stage_runs(
        job_id, _module_id(repo, (PROPOSALS.component_nm, PROPOSALS.module_nm))
    )[0]
    # 실제 Job 44처럼 정책 콜백은 아직이고 후보 등록은 선점 전 대기 중이다.
    snapshot_id = external._open_policy(repo, settings, job_id)
    repo.mark_running(snapshot_id)
    queued = repo.reopen_for_rerun(proposal, status=RunStatus.REQUESTED, retry_budget=3)
    repo.link_inputs(queued, [semantic])
    repo.resume_job(job_id)
    repo.commit()
    return job_id, semantic, queued, snapshot_id


def test_running_job_reopens_completed_step_and_queued_consumer_waits(
    db,
    postgres_dsn,
    make_connection,
):
    repo, settings = Transitions(db), _settings(postgres_dsn)
    job_id, old, proposal, snapshot_id = _running_after_semantic(repo, settings, make_connection)
    old_relation = _attempts(repo, job_id, RELATION)

    started = external.rerun_range(
        repo, settings, job_id, from_stage="semantic", to_stage="semantic"
    )
    repo.commit()
    rerun = repo.run(old.run_id)
    assert started.reopened == 1
    assert rerun.attempt_seq == old.attempt_seq + 1 and rerun.status is RunStatus.REQUESTED
    assert repo.run(snapshot_id).status is RunStatus.RUNNING
    assert repo.job(job_id).rerun_to_stage is None
    assert repo.job(job_id).rerun_started_at is None
    module = repo.module(PROPOSALS.component_nm, PROPOSALS.module_nm)
    assert not repo.pending(module.module_id, stale_minutes=30)
    assert repo.claim(module, limit=10, stale_minutes=30) == []

    result, settled = repo.settle(
        rerun.run_id,
        completed=True,
        output_uri=old.output_uri,
        max_attempt=3,
        attempt_seq=rerun.attempt_seq,
    )
    assert result == "completed"
    external.close_run(repo, settings, settled, completed=True)
    repo.commit()
    (claimed,) = repo.claim(module, limit=10, stale_minutes=30)
    assert claimed.run_id == proposal.run_id
    current_edges = [
        e for e in repo.run_edges(proposal.run_id) if e.child_attempt_seq == proposal.attempt_seq
    ]
    assert [(e.parent_run_id, e.parent_attempt_seq) for e in current_edges] == [
        (rerun.run_id, rerun.attempt_seq)
    ]
    assert _attempts(repo, job_id, RELATION) == old_relation


@pytest.mark.parametrize("claimed", [False, True])
def test_running_job_refuses_a_busy_consumer(db, postgres_dsn, make_connection, claimed):
    repo, settings = Transitions(db), _settings(postgres_dsn)
    job_id, old, proposal, _ = _running_after_semantic(repo, settings, make_connection)
    module = repo.module(PROPOSALS.component_nm, PROPOSALS.module_nm)
    repo.claim(module, limit=10, stale_minutes=30)
    if not claimed:
        repo.mark_running(proposal.run_id)
    with pytest.raises(external.Refused, match="후속 단계"):
        external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="semantic")
    assert repo.run(old.run_id).attempt_seq == old.attempt_seq


def test_running_job_only_allows_one_completed_step(db, postgres_dsn, make_connection):
    repo, settings = Transitions(db), _settings(postgres_dsn)
    job_id, old, _, _ = _running_after_semantic(repo, settings, make_connection)
    with pytest.raises(external.Refused, match="한 단계"):
        external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="semantic")
    external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="semantic")
    with pytest.raises(external.Refused, match="완료된 단계"):
        external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="semantic")
    assert repo.run(old.run_id).attempt_seq == old.attempt_seq + 1


def test_running_job_rerun_keeps_completed_child_lineage(db, postgres_dsn, make_connection):
    repo, settings = Transitions(db), _settings(postgres_dsn)
    job_id, semantic, _, _ = _running_after_semantic(repo, settings, make_connection)
    before = repo.run_edges(semantic.run_id)
    old = repo.stage_runs(job_id, _module_id(repo, EXTRACTOR))[0]
    external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="extract")
    outcome, settled = repo.settle(
        old.run_id,
        completed=True,
        output_uri=old.output_uri,
        max_attempt=3,
    )
    assert outcome == "completed"
    external.close_run(repo, settings, settled, completed=True)
    assert repo.run(semantic.run_id).attempt_seq == semantic.attempt_seq
    assert repo.run_edges(semantic.run_id) == before


def test_running_job_rerun_preserves_existing_range(db, postgres_dsn, make_connection):
    repo, settings = Transitions(db), _settings(postgres_dsn)
    job_id, _, _, _ = _running_after_semantic(repo, settings, make_connection)
    # 원래 범위가 수행 중인 채 정책 응답을 기다리는 경우에도 끝 칸을 덮지 않는다.
    db.execute(
        "UPDATE ardp.orc_job SET rerun_to_stage = 'package', rerun_started_at = now()"
        " WHERE job_id = %s",
        (job_id,),
    )
    original = repo.job(job_id)
    external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="semantic")
    after = repo.job(job_id)
    assert (after.rerun_to_stage, after.rerun_started_at) == (
        original.rerun_to_stage,
        original.rerun_started_at,
    )


def test_running_job_refuses_rerun_before_pending_review_import(db, postgres_dsn, make_connection):
    repo, settings = Transitions(db), _settings(postgres_dsn)
    job_id, _, _, _ = _running_after_semantic(repo, settings, make_connection)
    with pytest.raises(external.Refused, match="앞 단계"):
        external.rerun_range(repo, settings, job_id, from_stage="relation", to_stage="relation")
    assert _attempts(repo, job_id, RELATION) == [1]


def test_rerun_lock_prevents_dispatch_of_a_queued_consumer(db, postgres_dsn, make_connection):
    import psycopg
    from psycopg.rows import dict_row

    repo, settings = Transitions(db), _settings(postgres_dsn)
    job_id, _, _, _ = _running_after_semantic(repo, settings, make_connection)
    external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="semantic")
    with psycopg.connect(postgres_dsn, row_factory=dict_row) as other:
        other.execute("SET statement_timeout = '2s'")
        worker = Transitions(other)
        module = worker.module(PROPOSALS.component_nm, PROPOSALS.module_nm)
        assert worker.claim(module, limit=10, stale_minutes=30) == []
    repo.commit()


# ── ④ ⑤ pass ────────────────────────────────────────────────────────


def test_pass_adopts_the_last_extraction_without_calling_the_extractor(
    db, postgres_dsn, make_connection
):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a", "b"])
    old = {r.doc_id: r for r in repo.stage_runs(job_id, _module_id(repo, EXTRACTOR))}

    external.set_standby(repo, settings, job_id, "extract", on=True)
    external.rerun_range(repo, settings, job_id, from_stage="ingest", to_stage="semantic")
    _drive(repo, settings, job_id)
    repo.commit()

    for run in repo.stage_runs(job_id, _module_id(repo, EXTRACTOR)):
        assert run.status is RunStatus.COMPLETED
        assert run.status_msg and run.status_msg.startswith(PASSED_PREFIX)
        assert run.output_uri == old[run.doc_id].output_uri, "패스인데 다른 결과를 채택했다"
        assert run.requested_at is None, "패스인데 컴포넌트로 보냈다"
    assert _attempts(repo, job_id, SEMANTIC) == [2, 2], "패스 뒤 의미 분석이 이어지지 않았다"
    assert _attempts(repo, job_id, RELATION) == [1]


def test_pass_refuses_when_a_document_has_no_result(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a", "b"])
    (victim, _) = repo.stage_runs(job_id, _module_id(repo, EXTRACTOR))
    db.execute("UPDATE ardp.orc_run SET status = 'FAILED' WHERE run_id = %s", (victim.run_id,))
    with pytest.raises(external.Refused) as caught:
        external.set_standby(repo, settings, job_id, "extract", on=True)
    assert caught.value.status == 409
    assert caught.value.extra.get("missing") == [victim.doc_id]
    assert repo.job(job_id).standby_stages == ()


# ── ⑥ hold · 검수 ────────────────────────────────────────────────────


def test_hold_stands_by_for_review_then_approve_sends_it(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    external.set_standby(repo, settings, job_id, "relation", on=True)

    external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="package")
    _drive(repo, settings, job_id)
    repo.commit()

    (relation,) = repo.stage_runs(job_id, _module_id(repo, RELATION))
    assert relation.status is RunStatus.STANDBY
    assert repo.job(job_id).status is JobStatus.STANDBY, "열린 것이 검수 대기뿐인데 Job 이 안 섰다"
    assert repo.pending(_module_id(repo, RELATION), stale_minutes=30) is False

    assert external.approve_stage(repo, job_id, "relation") == 1
    assert repo.job(job_id).status is JobStatus.RUNNING
    _drive(repo, settings, job_id)
    repo.commit()
    assert _attempts(repo, job_id, BUNDLING) == [2]
    assert repo.job(job_id).status is JobStatus.DONE


def test_reject_closes_the_review_and_the_job(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    external.set_standby(repo, settings, job_id, "relation", on=True)
    external.rerun_range(repo, settings, job_id, from_stage="semantic", to_stage="package")
    _drive(repo, settings, job_id)

    assert external.reject_stage(repo, job_id, "relation", rejected_by="kim") == 1
    repo.commit()
    (relation,) = repo.stage_runs(job_id, _module_id(repo, RELATION))
    assert relation.status is RunStatus.ABORTED and "kim" in (relation.status_msg or "")
    assert _attempts(repo, job_id, BUNDLING) == [1], "반려했는데 다음 칸을 열었다"
    assert repo.job(job_id).status is JobStatus.DONE


def test_turning_hold_on_mid_run_moves_the_queue_to_review(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    external.rerun_range(repo, settings, job_id, from_stage="relation", to_stage="relation")
    (queued,) = repo.stage_runs(job_id, _module_id(repo, RELATION))
    assert queued.status is RunStatus.REQUESTED

    external.set_standby(repo, settings, job_id, "relation", on=True)
    (held,) = repo.stage_runs(job_id, _module_id(repo, RELATION))
    assert held.status is RunStatus.STANDBY
    assert repo.job(job_id).status is JobStatus.STANDBY

    # 끄더라도 이미 검수 대기인 run 은 승인 · 반려로만 움직인다.
    external.set_standby(repo, settings, job_id, "relation", on=False)
    (still,) = repo.stage_runs(job_id, _module_id(repo, RELATION))
    assert still.status is RunStatus.STANDBY


def test_approve_without_review_is_refused(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    job_id = _finished_job(repo, _settings(postgres_dsn), make_connection, ["a"])
    with pytest.raises(external.Refused) as caught:
        external.approve_stage(repo, job_id, "relation")
    assert caught.value.status == 409


# ── ⑦ 전송 직전 ──────────────────────────────────────────────────────


def test_a_run_moved_to_review_after_the_claim_is_not_sent(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    external.rerun_range(repo, settings, job_id, from_stage="relation", to_stage="relation")
    relation = repo.module(*RELATION)
    batch = repo.claim(relation, limit=10, stale_minutes=30)
    assert len(batch) == 1

    external.set_standby(repo, settings, job_id, "relation", on=True)
    assert repo.not_requested(batch) == {batch[0].run_id}


# ── ⑨ 검수 대기 중 재수행 ───────────────────────────────────────────


def _job_waiting_for_relation_review(
    repo: Transitions, settings: OrchestratorSettings, make_connection, names: list[str]
) -> int:
    """첫 실행이 관계 분석 검수에서 멈춘 Job — 범위 재수행 이력이 없다."""
    job_id = repo.create_job(title="검수 대기", parameters={})
    make_connection(job_id, nm="목적지", direction_type="destination")
    connector = _module_id(repo, CONNECTOR)
    for name in names:
        input_uri = f"/incoming/{name}.pdf"
        run_id = identity.run_id(job_id, connector, None, input_uri)
        assert repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=connector,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            status=RunStatus.REQUESTED,
            doc_id=run_id,
        )
    external.set_standby(repo, settings, job_id, "relation", on=True)
    assert repo.start_job(job_id)
    _drive(repo, settings, job_id)
    repo.commit()
    job = repo.job(job_id)
    assert job is not None and job.status is JobStatus.STANDBY, job.status_msg
    assert job.rerun_to_stage is None
    return job_id


def test_rerun_under_review_stops_before_the_review_and_approval_finishes_the_job(
    db, postgres_dsn, make_connection
):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _job_waiting_for_relation_review(repo, settings, make_connection, ["a"])

    started = external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="extract")
    assert started.reopened == 1
    assert repo.job(job_id).status is JobStatus.RUNNING

    with pytest.raises(external.Refused) as caught:
        external.approve_stage(repo, job_id, "relation")
    assert caught.value.status == 409, "앞 칸이 다시 도는 동안 승인했다"
    (still,) = repo.stage_runs(job_id, _module_id(repo, RELATION))
    assert still.status is RunStatus.STANDBY

    _drive(repo, settings, job_id)
    repo.commit()
    assert _attempts(repo, job_id, EXTRACTOR) == [2]
    assert _attempts(repo, job_id, SEMANTIC) == [1], "끝 칸을 넘어 다음 칸을 열었다"
    assert repo.job(job_id).status is JobStatus.STANDBY, "재수행이 끝났는데 검수로 안 돌아갔다"

    assert external.approve_stage(repo, job_id, "relation") == 1
    assert repo.job(job_id).rerun_to_stage is None
    _drive(repo, settings, job_id)
    repo.commit()
    assert _attempts(repo, job_id, BUNDLING) == [1], "승인했는데 패키징이 열리지 않았다"
    assert _attempts(repo, job_id, PUBLISHING) == [1]
    assert repo.job(job_id).status is JobStatus.DONE


@pytest.mark.parametrize(
    ("from_stage", "to_stage"),
    [("relation", "relation"), ("extract", "relation"), ("semantic", "package")],
)
def test_rerun_under_review_refuses_a_range_reaching_the_review(
    db, postgres_dsn, make_connection, from_stage, to_stage
):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _job_waiting_for_relation_review(repo, settings, make_connection, ["a"])

    with pytest.raises(external.Refused) as caught:
        external.rerun_range(repo, settings, job_id, from_stage=from_stage, to_stage=to_stage)
    assert caught.value.status == 409
    job = repo.job(job_id)
    assert job.status is JobStatus.STANDBY and job.rerun_to_stage is None, "거절했는데 바뀌었다"


def test_rerun_under_review_keeps_the_end_of_an_enclosing_range(db, postgres_dsn, make_connection):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])
    external.set_standby(repo, settings, job_id, "relation", on=True)
    external.rerun_range(repo, settings, job_id, from_stage="relation", to_stage="relation")
    assert repo.job(job_id).status is JobStatus.STANDBY

    with pytest.raises(external.Refused) as caught:
        external.rerun_range(repo, settings, job_id, from_stage="extract", to_stage="extract")
    assert caught.value.status == 409
    assert repo.job(job_id).rerun_to_stage == "relation", "범위의 끝 칸을 덮어썼다"


# ── ⑧ API ────────────────────────────────────────────────────────────


@pytest.fixture()
def client(db, postgres_dsn: str) -> TestClient:
    return TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )


def test_api_rerun_range_and_review(db, postgres_dsn, make_connection, client):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = _finished_job(repo, settings, make_connection, ["a"])

    put = client.put(f"/jobs/{job_id}/steps/package/standby", json={"on": True})
    assert put.status_code == 200, put.text
    assert put.json()["kind"] == "hold" and put.json()["standby_stages"] == ["package"]

    res = client.post(
        f"/jobs/{job_id}/steps/rerun-range", json={"from": "relation", "to": "package"}
    )
    assert res.status_code == 202, res.text
    body = res.json()
    assert body["from"] == "relation" and body["to"] == "package" and body["reopened"] == 1

    _drive(repo, settings, job_id)
    repo.commit()
    assert client.get("/jobs?state=STANDBY").json()["total"] == 1
    assert client.delete(f"/jobs/{job_id}").status_code == 409

    approved = client.post(f"/jobs/{job_id}/steps/package/approve")
    assert approved.status_code == 200, approved.text
    assert approved.json()["moved"] == 1 and approved.json()["job_status"] == "RUNNING"

    detail = client.get(f"/jobs/{job_id}").json()
    assert detail["rerun"]["to"] == "package"
    cells = {c["id"]: c for c in client.get(f"/jobs/{job_id}/details").json()["stages"]}
    assert cells["package"]["standby"] is True and cells["package"]["standby_kind"] == "hold"


def test_api_rerun_range_refusal_body(db, postgres_dsn, make_connection, client):
    repo = Transitions(db)
    job_id = _finished_job(repo, _settings(postgres_dsn), make_connection, ["a"])
    res = client.post(f"/jobs/{job_id}/steps/rerun-range", json={"from": "package", "to": "ingest"})
    assert res.status_code == 422
    assert res.json()["ok"] is False


def test_api_running_job_reruns_only_the_completed_step(db, postgres_dsn, make_connection, client):
    repo = Transitions(db)
    job_id, old, _, _ = _running_after_semantic(repo, _settings(postgres_dsn), make_connection)
    res = client.post(
        f"/jobs/{job_id}/steps/rerun-range",
        json={"from": "semantic", "to": "semantic"},
    )
    assert res.status_code == 202, res.text
    assert res.json()["reopened"] == 1
    assert repo.run(old.run_id).attempt_seq == old.attempt_seq + 1
    assert repo.job(job_id).status is JobStatus.RUNNING
    assert (
        client.post(
            f"/jobs/{job_id}/steps/rerun-range",
            json={"from": "semantic", "to": "semantic"},
        ).status_code
        == 409
    )
