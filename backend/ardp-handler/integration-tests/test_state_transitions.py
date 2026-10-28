"""상태 전이표 집행 — 코드가 만든 전이가 표(`state.RUN_TRANSITIONS` · `JOB_TRANSITIONS`)와 같은가.

표가 정본이다 (설계 0008 §1.3). 실제 Postgres 에 트리거를 걸어 `orc_run` · `orc_job` 의 상태가
바뀔 때마다(새 행 포함) `(전, 후)` 를 적고, 실제 코드 경로로 시나리오를 돌린 뒤 두 방향을 본다.

    ① 일어난 전이 ⊆ 표 — 표에 없는 전이가 조용히 생기면 깨진다
    ② 표 ⊆ 일어난 전이 — 표에 적었는데 아무 코드도 안 만드는 전이(죽은 줄)가 있으면 깨진다

시나리오는 상태를 손으로 쓰지 않는다 — 전부 `Transitions` · `external` 의 함수로만 옮긴다.
손으로 쓰면 「코드가 만든 전이」가 아니게 된다.
"""

from __future__ import annotations

from ardp_handler import identity
from ardp_handler.adapters.transitions import Transitions
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.stages.table import PIPELINE, PROPOSALS
from ardp_handler.state import JOB_TRANSITIONS, RUN_TRANSITIONS, RunStatus, RunType

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
RELATION = ("ardp-domain-context-relation", "relation_analysis")

_LOG = """
CREATE TABLE ardp.orc_transition_log (tbl text, old_status text, new_status text);
CREATE FUNCTION ardp.log_transition() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO ardp.orc_transition_log VALUES (TG_TABLE_NAME, NULL, NEW.status);
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO ardp.orc_transition_log VALUES (TG_TABLE_NAME, OLD.status, NEW.status);
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER orc_run_transition AFTER INSERT OR UPDATE ON ardp.orc_run
    FOR EACH ROW EXECUTE FUNCTION ardp.log_transition();
CREATE TRIGGER orc_job_transition AFTER INSERT OR UPDATE ON ardp.orc_job
    FOR EACH ROW EXECUTE FUNCTION ardp.log_transition();
"""


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://handler.test:3071",
        callback_secret="s",
        max_attempt_count=3,
        _env_file=None,
    )


def _module(repo: Transitions, pair: tuple[str, str]):
    module = repo.module(*pair)
    assert module is not None
    return module


def _all_modules(repo: Transitions) -> list[int]:
    return [_module(repo, (s.component_nm, s.module_nm)).module_id for s in (*PIPELINE, PROPOSALS)]


def _send(repo: Transitions, runs) -> None:
    """전송 — 선점하고 202 를 받은 것처럼 `RUNNING` 으로 (센서 · 컴포넌트의 대역)."""
    for run in runs:
        repo.mark_running(run.run_id, attempt_seq=run.attempt_seq)


def _drive(repo: Transitions, settings: OrchestratorSettings, job_id: int) -> None:
    """큐에 있는 것을 보내고 성공 콜백으로 정산한다 — 끝날 때까지."""
    for _ in range(20):
        queued = repo.runs_in_status(job_id, _all_modules(repo), RunStatus.REQUESTED)
        if not queued:
            return
        _send(repo, queued)
        for run in queued:
            output = f"s3://ardp/job/{job_id}/{run.component_id}/{run.run_id}/out.json"
            #: 제안 가져오기는 새 후보 0건 — 관계 분석이 검수 대기 없이 열린다 (GV-IF-002).
            created = '{"created": 0}' if run.module_nm == PROPOSALS.module_nm else None
            outcome, settled = repo.settle(
                run.run_id, completed=True, output_uri=output, status_msg=created, max_attempt=3
            )
            assert outcome == "completed" and settled is not None
            external.close_run(repo, settings, settled, completed=True)


def _registered_job(repo: Transitions, make_connection, names: list[str]) -> int:
    """등록 — Job DRAFT, 1단계 run REGISTERED (등록 API 가 하는 그대로)."""
    job_id = repo.create_job(title="전이표", parameters={})
    make_connection(job_id, nm="목적지", direction_type="destination")
    connector = _module(repo, CONNECTOR)
    for name in names:
        input_uri = f"/incoming/{name}.pdf"
        run_id = identity.run_id(job_id, connector.module_id, None, input_uri)
        repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=connector.module_id,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            status=RunStatus.REGISTERED,
            doc_id=run_id,
        )
    return job_id


def _finished_job(repo, settings, make_connection, names: list[str]) -> int:
    job_id = _registered_job(repo, make_connection, names)
    assert repo.start_job(job_id)
    repo.activate(job_id)
    _drive(repo, settings, job_id)
    return job_id


def _scenarios(repo: Transitions, settings: OrchestratorSettings, make_connection) -> None:
    # ── 등록 → 시작 → 전송 → 콜백 → 끝까지
    #    Job DRAFT→RUNNING→DONE · run REGISTERED→REQUESTED→RUNNING→COMPLETED
    job = _finished_job(repo, settings, make_connection, ["a", "b"])

    # ── 실패 — 콜백 실패(재시도 새 행) · 4xx(대기열에서 확정) · 대상 0 (RUNNING→FAILED Job)
    failing = _registered_job(repo, make_connection, ["f"])
    repo.start_job(failing)
    repo.activate(failing)
    (queued,) = repo.runs_in_status(failing, _all_modules(repo), RunStatus.REQUESTED)
    _send(repo, [queued])
    outcome, _ = repo.settle(queued.run_id, completed=False, status_msg="500", max_attempt=3)
    assert outcome == "failed"  # RUNNING→FAILED + 새 시도 REQUESTED
    (retry,) = repo.runs_in_status(failing, _all_modules(repo), RunStatus.REQUESTED)
    assert repo.fail(
        retry.run_id, status_msg="404", max_attempt=3, permanent=True, attempt_seq=retry.attempt_seq
    )  # REQUESTED→FAILED
    assert repo.abort_job(failing, "전이표 — 대상이 다 실패")  # Job RUNNING→FAILED

    # ── 닫힌 Job 을 다시 — FAILED→RUNNING (범위 재수행은 앞 칸 결과가 있어야 해서 ingest 부터)
    external.rerun_range(repo, settings, failing, from_stage="ingest", to_stage="ingest")
    _drive(repo, settings, failing)

    # ── 검수 대기 — hold 칸으로 열기(새 행 STANDBY) · Job RUNNING→STANDBY
    #    승인 · Job STANDBY→RUNNING
    external.set_standby(repo, settings, job, "relation", on=True)
    external.rerun_range(repo, settings, job, from_stage="relation", to_stage="relation")
    assert external.approve_stage(repo, job, "relation") == 1
    _drive(repo, settings, job)

    # ── 실행 중 hold 켜기(REQUESTED→STANDBY) · 반려(STANDBY→ABORTED) · Job STANDBY→DONE
    external.set_standby(repo, settings, job, "relation", on=False)
    external.rerun_range(repo, settings, job, from_stage="relation", to_stage="relation")
    external.set_standby(repo, settings, job, "relation", on=True)
    assert external.reject_stage(repo, job, "relation") == 1
    external.set_standby(repo, settings, job, "relation", on=False)

    # ── 패스 — 새 행 COMPLETED(채택) · 대기열에서 COMPLETED(실행 중 pass 켜기)
    external.set_standby(repo, settings, job, "extract", on=True)
    external.rerun_range(repo, settings, job, from_stage="extract", to_stage="extract")
    external.set_standby(repo, settings, job, "extract", on=False)
    external.rerun_range(repo, settings, job, from_stage="extract", to_stage="extract")
    external.set_standby(repo, settings, job, "extract", on=True)
    external.set_standby(repo, settings, job, "extract", on=False)

    # ── 패스할 결과가 없는 문서 — 새 행 FAILED
    connector = _module(repo, CONNECTOR)
    (target,) = repo.stage_runs(job, connector.module_id)[:1]
    repo.insert_closed(
        run_id=target.run_id,
        job_id=job,
        module_id=connector.module_id,
        run_type=target.run_type,
        input_uri=target.input_uri,
        status=RunStatus.FAILED,
        status_msg="패스할 결과 없음",
        previous=target,
    )

    # ── 취소 — 대기열 · 보낸 것 · 검수 대기를 ABORTED
    cancelled = _registered_job(repo, make_connection, ["x", "y"])
    repo.start_job(cancelled)
    repo.activate(cancelled)
    first, _second = repo.runs_in_status(cancelled, _all_modules(repo), RunStatus.REQUESTED)
    _send(repo, [first])  # 하나는 보냈고 하나는 대기열
    assert external.cancel_job(repo, cancelled) == 2

    standby_cancel = _finished_job(repo, settings, make_connection, ["s"])
    external.set_standby(repo, settings, standby_cancel, "relation", on=True)
    external.rerun_range(repo, settings, standby_cancel, from_stage="relation", to_stage="relation")
    assert external.cancel_job(repo, standby_cancel) == 1  # STANDBY→ABORTED · Job STANDBY→DONE


def _observed(db, table: str) -> set[tuple[str | None, str]]:
    rows = db.execute(
        "SELECT DISTINCT old_status, new_status FROM ardp.orc_transition_log WHERE tbl = %s",
        (table,),
    ).fetchall()
    return {(r["old_status"], r["new_status"]) for r in rows}


def _declared(table) -> set[tuple[str | None, str]]:
    return {(None if old is None else old.value, new.value) for old, new in table}


def test_the_code_makes_exactly_the_declared_transitions(db, postgres_dsn, make_connection):
    db.execute(_LOG)
    db.commit()
    repo = Transitions(db)
    _scenarios(repo, _settings(postgres_dsn), make_connection)
    db.commit()

    for table, declared in (("orc_run", RUN_TRANSITIONS), ("orc_job", JOB_TRANSITIONS)):
        observed, expected = _observed(db, table), _declared(declared)
        assert observed <= expected, (
            f"{table}: 표에 없는 전이를 코드가 만들었다 — {sorted(observed - expected, key=str)}. "
            "state.py 의 전이표에 적거나 코드를 고친다"
        )
        assert expected <= observed, (
            f"{table}: 표에 있는데 아무 코드도 안 만드는 전이 — "
            f"{sorted(expected - observed, key=str)}. "
            "죽은 줄이면 표에서 지우고, 아니면 시나리오를 보탠다"
        )
