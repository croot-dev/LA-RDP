"""문서 신원(`orc_run.doc_id`)은 실제 Postgres 로 확인한다 (ddl/017).

한 문서의 사슬과 판 스냅샷 하나로 다섯 가지를 본다.

    ① 수집 → 추출 → 의미 분석이 모두 수집 run_id 를 갖는다
    ② 의미 분석에 판 스냅샷 간선이 붙어도 값이 바뀌지 않는다 · 판 스냅샷은 NULL 이다
    ③ 실패 후 재시도 행(`fail`)도 같은 값이다
    ④ 사람이 연 재시도(`retry_failed`)도 같은 값이다
    ⑤ 017 의 백필이 같은 값을 복원하고, 판 스냅샷 간선을 따라가지 않는다
"""

from __future__ import annotations

from pathlib import Path

from ardp_app_orchestrator import identity
from ardp_app_orchestrator.adapters.transitions import Transitions
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages import external
from ardp_app_orchestrator.state import RunStatus, RunType

_DDL_017 = Path(__file__).resolve().parent.parent / "schema" / "ddl" / "017_run_doc_id.sql"


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        max_attempt_count=3,
        _env_file=None,
    )


def _collect(repo: Transitions, job_id: int) -> str:
    """수집 run 하나를 RUNNING 으로 — 등록(`register_targets`)이 하듯 doc_id 는 자기 run_id."""
    module = repo.module("ardp-connector", "main")
    assert module is not None
    input_uri = "/upload/a.pdf"
    run_id = identity.run_id(job_id, module.module_id, None, input_uri)
    assert repo.open_run(
        run_id=run_id,
        job_id=job_id,
        module_id=module.module_id,
        run_type=RunType.ONE_FILE,
        input_uri=input_uri,
        status=RunStatus.RUNNING,
        doc_id=run_id,
    )
    return run_id


def _complete(repo: Transitions, settings: OrchestratorSettings, run_id: str, output: str):
    """성공 콜백 한 건 — `api.callback` 이 하는 그대로 (정산 + 뒤처리, 한 트랜잭션)."""
    outcome, settled = repo.settle(
        run_id, completed=True, output_uri=output, component_version="0.1.0", max_attempt=3
    )
    assert outcome == "completed" and settled is not None
    external.close_run(repo, settings, settled, completed=True)
    repo.commit()
    return settled


def _only(repo: Transitions, job_id: int, component_nm: str, module_nm: str):
    module = repo.module(component_nm, module_nm)
    assert module is not None
    (run,) = repo.stage_runs(job_id, module.module_id)
    return run


def _doc_ids(db, job_id: int) -> dict[tuple[str, int], str | None]:
    rows = db.execute(
        "SELECT run_id, attempt_seq, doc_id FROM ardp.orc_run WHERE job_id = %s", (job_id,)
    ).fetchall()
    return {
        (str(r["run_id"]), r["attempt_seq"]): (str(r["doc_id"]) if r["doc_id"] else None)
        for r in rows
    }


def test_every_run_of_a_document_carries_the_collection_run_id(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="문서 신원", parameters={})
    assert repo.start_job(job_id)

    # ① 수집 → 추출 → 의미 분석
    collected = _collect(repo, job_id)
    _complete(repo, settings, collected, f"s3://ardp/job/{job_id}/3/{collected}/a.pdf")
    extract = _only(repo, job_id, "ardp-extractor", "main")
    assert extract.doc_id == collected, "추출 run 이 수집 run_id 를 물려받지 않았다"
    _complete(repo, settings, extract.run_id, f"s3://ardp/job/{job_id}/4/{extract.run_id}/doc.json")
    semantic = _only(repo, job_id, "ardp-domain-context-semantic", "semantic_analysis")
    assert semantic.doc_id == collected, "의미 분석 run 이 수집 run_id 를 물려받지 않았다"

    # ② 판 스냅샷 — Job 단위 run 이고, 의미 분석의 두 번째 부모가 된다 (`_deliver_policy`)
    snapshot_id = external._open_policy(repo, settings, job_id)
    assert snapshot_id is not None
    outcome, snapshot = repo.settle(
        snapshot_id,
        completed=True,
        output_uri=f"s3://ardp/job/{job_id}/7/{snapshot_id}/gov.json",
        max_attempt=3,
    )
    assert outcome == "completed" and snapshot is not None
    snapshot = repo.run(snapshot_id)
    repo.link_inputs(semantic, [snapshot])
    db.commit()
    assert repo.run(snapshot_id).doc_id is None, "판 스냅샷은 문서가 아니다"
    assert repo.run(semantic.run_id).doc_id == collected, "판 간선이 문서 신원을 바꿨다"

    # ③ 실패 → 재시도 행. 간선 복사에 판 간선이 섞여 있어도 값은 이전 시도에서 온다
    for seq in (1, 2, 3):
        repo.mark_running(semantic.run_id, attempt_seq=seq)
        repo.fail(semantic.run_id, status_msg="EOF", max_attempt=3, attempt_seq=seq)
        db.commit()
    ids = _doc_ids(db, job_id)
    assert [ids[(semantic.run_id, s)] for s in (1, 2, 3)] == [collected] * 3

    # ④ 격리된 run 을 사람이 다시 연다
    failed = repo.run(semantic.run_id)
    assert failed.status is RunStatus.FAILED
    assert repo.retry_failed(failed, retry_budget=1, backfill_engine_run_id=None, reopened_by="t")
    db.commit()
    assert repo.run(semantic.run_id).doc_id == collected


def test_backfill_restores_the_value_and_ignores_the_policy_edge(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="백필", parameters={})
    assert repo.start_job(job_id)
    collected = _collect(repo, job_id)
    _complete(repo, settings, collected, f"s3://ardp/job/{job_id}/3/{collected}/a.pdf")
    extract = _only(repo, job_id, "ardp-extractor", "main")
    _complete(repo, settings, extract.run_id, f"s3://ardp/job/{job_id}/4/{extract.run_id}/doc.json")
    semantic = _only(repo, job_id, "ardp-domain-context-semantic", "semantic_analysis")
    snapshot_id = external._open_policy(repo, settings, job_id)
    repo.settle(
        snapshot_id,
        completed=True,
        output_uri=f"s3://ardp/job/{job_id}/7/{snapshot_id}/gov.json",
        max_attempt=3,
    )
    repo.link_inputs(semantic, [repo.run(snapshot_id)])
    db.commit()
    before = _doc_ids(db, job_id)

    #: 017 이전의 행 — 값이 없다. 마이그레이션을 다시 돌리면 백필이 채운다.
    db.execute("UPDATE ardp.orc_run SET doc_id = NULL WHERE job_id = %s", (job_id,))
    db.execute(_DDL_017.read_text(encoding="utf-8"))
    db.commit()

    after = _doc_ids(db, job_id)
    assert after == before, "백필한 값이 run 을 열 때 정한 값과 다르다"
    assert after[(snapshot_id, 1)] is None, "백필이 판 스냅샷에 값을 넣었다"
    assert {after[(r, 1)] for r in (collected, extract.run_id, semantic.run_id)} == {collected}
