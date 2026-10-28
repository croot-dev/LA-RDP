"""계보는 실제 Postgres 로 확인한다 — 간선은 SQL 이고, 울타리도 SQL 이다 (ddl/007).

시나리오는 하나의 Job 에서 다섯 가지를 본다.

    ① 1-file — connector 가 끝나면 extractor run 이 열리고 간선 1개가 «같은 트랜잭션»에 남는다
    ② n:1 — extractor 둘이 끝나면 의미 분석 하나가 열리고 부모 둘이 간선으로 남는다
    ③ 재시도 — 자식이 실패해 새 시도가 열리면 입력 간선이 새 시도로 복사된다
    ④ 울타리 — 시도 1 의 늦은 콜백은 열린 시도 2 를 옮기지 못한다
    ⑤ 재개 — 격리된 run 에 `retry_failed` 가 새 예산을 주고, `resume_stage` 가 Job 을 다시 연다

그리고 에셋 층의 재료 — 「무엇이 새로 끝났나」(`stages_completed_since`)와 계보 API.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ardp_handler import identity
from ardp_handler.adapters.transitions import Transitions
from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import assets, external
from ardp_handler.stages.table import first_stage
from ardp_handler.state import JobStatus, RunStatus, RunType
from fastapi.testclient import TestClient


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        max_attempt_count=3,
        _env_file=None,
    )


def _running(repo: Transitions, job_id: int, component_nm: str, names: list[str]) -> list[str]:
    """그 단계의 run 을 RUNNING 으로 놓는다 — 컨테이너가 처리 중인 상태."""
    module = repo.module(component_nm, "main")
    assert module is not None
    run_ids = []
    for name in names:
        input_uri = f"s3://ardp/job/{job_id}/src/{name}.pdf"
        run_id = identity.run_id(job_id, module.module_id, None, input_uri)
        assert repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=module.module_id,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            status=RunStatus.RUNNING,
        )
        run_ids.append(run_id)
    return run_ids


def _complete(
    repo: Transitions,
    settings: OrchestratorSettings,
    run_id: str,
    output: str,
    status_msg: str | None = None,
):
    """성공 콜백 한 건 — `api.callback` 이 하는 그대로 (정산 + 뒤처리, 한 트랜잭션)."""
    outcome, settled = repo.settle(
        run_id,
        completed=True,
        output_uri=output,
        status_msg=status_msg,
        component_version="0.2.0",
        max_attempt=3,
    )
    assert outcome == "completed" and settled is not None
    external.close_run(repo, settings, settled, completed=True)
    repo.commit()
    return settled


def _stage_runs(repo: Transitions, job_id: int, component_nm: str, module_nm: str = "main"):
    module = repo.module(component_nm, module_nm)
    assert module is not None
    return repo.stage_runs(job_id, module.module_id)


# ── ① 1-file 은 1:1 이라도 행이다 ────────────────────────────────────


def test_a_completed_run_opens_its_child_and_records_the_edge(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="계보", parameters={})
    assert repo.start_job(job_id)
    (collected,) = _running(repo, job_id, "ardp-connector", ["a"])

    parent = _complete(repo, settings, collected, f"s3://ardp/job/{job_id}/3/{collected}/a.pdf")

    (child,) = _stage_runs(repo, job_id, "ardp-extractor")
    assert child.input_uri == parent.output_uri, "자식의 입력이 부모의 산출물이 아니다"
    (edge,) = repo.run_edges(collected)
    assert (edge.parent_run_id, edge.parent_attempt_seq) == (collected, 1)
    assert (edge.child_run_id, edge.child_attempt_seq) == (child.run_id, 1)
    assert edge.input_uri == parent.output_uri
    #: 성공 콜백이 실어 온 버전이 «그 시도 행»에 남는다.
    assert repo.run(collected).component_version == "0.2.0"


# ── ② 의미 분석은 파일별, 관계 추출은 n:1 배리어 ────────────────


def test_semantic_runs_follow_each_file_and_relation_waits_for_all(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="n:1", parameters={})
    assert repo.start_job(job_id)
    first, second = _running(repo, job_id, "ardp-extractor", ["a", "b"])

    first_output = f"s3://ardp/job/{job_id}/4/{first}/a.json"
    second_output = f"s3://ardp/job/{job_id}/4/{second}/b.json"
    _complete(repo, settings, first, first_output)
    (first_semantic,) = _stage_runs(
        repo, job_id, "ardp-domain-context-semantic", "semantic_analysis"
    )
    assert first_semantic.input_uri == first_output
    assert [e.parent_run_id for e in repo.run_edges(first_semantic.run_id)] == [first]
    assert not _stage_runs(repo, job_id, "ardp-domain-context-relation", "relation_analysis")

    _complete(repo, settings, second, second_output)
    semantic = _stage_runs(repo, job_id, "ardp-domain-context-semantic", "semantic_analysis")
    assert len(semantic) == 2
    second_semantic = next(run for run in semantic if run.run_id != first_semantic.run_id)
    assert second_semantic.input_uri == second_output
    assert [e.parent_run_id for e in repo.run_edges(second_semantic.run_id)] == [second]

    _complete(
        repo,
        settings,
        first_semantic.run_id,
        f"s3://ardp/job/{job_id}/5/{first_semantic.run_id}/a.json",
    )
    assert not _stage_runs(repo, job_id, "ardp-domain-context-relation", "relation_analysis")
    _complete(
        repo,
        settings,
        second_semantic.run_id,
        f"s3://ardp/job/{job_id}/5/{second_semantic.run_id}/b.json",
    )
    #: 의미 분석이 다 끝나면 관계 분석보다 제안 가져오기가 먼저다 (GV-IF-002). 같은 문서를 읽는다.
    assert not _stage_runs(repo, job_id, "ardp-domain-context-relation", "relation_analysis")
    (imported,) = _stage_runs(repo, job_id, "ardp-governance", "proposal_import")
    assert imported.input_uri == f"s3://ardp/job/{job_id}/{first_semantic.component_id}/"
    assert {e.parent_run_id for e in repo.run_edges(imported.run_id)} == {
        first_semantic.run_id,
        second_semantic.run_id,
    }
    _complete(
        repo,
        settings,
        imported.run_id,
        f"s3://ardp/job/{job_id}/{imported.component_id}/{imported.run_id}/proposal_report.json",
        status_msg='{"created": 0}',
    )
    (relation,) = _stage_runs(repo, job_id, "ardp-domain-context-relation", "relation_analysis")
    #: 관계 분석은 문서별 산출물을 읽는 단계(`Stage.documents`)라 입력은 Job 폴더가 아니라
    #: 의미 분석 «컴포넌트» 폴더다 (`_barrier_input`). 무엇을 읽을지는 `documents` 가 정한다.
    assert relation.input_uri == (f"s3://ardp/job/{job_id}/{first_semantic.component_id}/")
    assert relation.status is RunStatus.REQUESTED, "새 후보가 없으면 검수 대기 없이 간다"
    #: 관계 분석의 부모는 의미 분석 run 들 그대로다 — 가져오기는 문서를 바꾸지 않는다.
    assert {e.parent_run_id for e in repo.run_edges(relation.run_id)} == {
        first_semantic.run_id,
        second_semantic.run_id,
    }


# ── ③ 재시도는 입력 간선을 물려받는다 ────────────────────────────────


def test_a_retry_attempt_keeps_the_same_inputs(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="재시도", parameters={})
    assert repo.start_job(job_id)
    (collected,) = _running(repo, job_id, "ardp-connector", ["a"])
    _complete(repo, settings, collected, f"s3://ardp/job/{job_id}/3/{collected}/a.pdf")
    (child,) = _stage_runs(repo, job_id, "ardp-extractor")

    #: 시도 1 이 실패 — 한계 안이라 시도 2 가 열린다.
    repo.mark_running(child.run_id, attempt_seq=1)
    assert repo.fail(child.run_id, status_msg="EOF", max_attempt=3, attempt_seq=1) is False
    db.commit()

    edges = repo.run_edges(child.run_id)
    assert sorted(e.child_attempt_seq for e in edges) == [1, 2], "시도 2 에 입력 간선이 없다"
    assert all(e.parent_attempt_seq == 1 for e in edges), "부모의 «성공한 시도»가 바뀌었다"


# ── ④ 울타리 — 늦은 콜백은 자기 시도만 ───────────────────────────────


def test_a_late_callback_from_the_old_attempt_cannot_settle_the_new_one(db, postgres_dsn):
    repo = Transitions(db)
    job_id = repo.create_job(title="울타리", parameters={})
    assert repo.start_job(job_id)
    (run_id,) = _running(repo, job_id, "ardp-extractor", ["a"])
    assert repo.fail(run_id, status_msg="timeout", max_attempt=3, attempt_seq=1) is False
    db.commit()
    assert repo.run(run_id).attempt_seq == 2

    #: 시도 1 의 콜백이 늦게 온다 — 열린 시도가 아니다.
    outcome, _ = repo.settle(
        run_id, completed=True, output_uri="s3://ardp/late", max_attempt=3, attempt_seq=1
    )
    assert outcome == "already"
    repo.mark_running(run_id, attempt_seq=1)
    repo.release(run_id, attempt_seq=1)
    db.commit()

    latest = repo.run(run_id)
    assert (latest.attempt_seq, latest.status) == (2, RunStatus.REQUESTED), (
        "늦은 신호가 시도 2 를 옮겼다"
    )
    assert latest.output_uri is None


# ── ⑤ 재개 — 격리된 run 에 새 예산 ───────────────────────────────────


def test_backfill_grants_a_new_budget_and_reopens_the_job(db, postgres_dsn, monkeypatch) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="재개", parameters={})
    assert repo.start_job(job_id)
    ok, bad = _running(repo, job_id, "ardp-connector", ["a", "b"])
    _complete(repo, settings, ok, f"s3://ardp/job/{job_id}/3/{ok}/a.pdf")

    #: b 는 3회 실패로 격리된다. a 의 자식(extractor)이 열려 있어 Job 은 아직 RUNNING 이다.
    for seq in (1, 2):
        assert repo.fail(bad, status_msg="EOF", max_attempt=3, attempt_seq=seq) is False
        repo.mark_running(bad, attempt_seq=seq + 1)
    assert repo.fail(bad, status_msg="EOF", max_attempt=3, attempt_seq=3) is True
    db.commit()
    assert repo.run(bad).status is RunStatus.FAILED

    monkeypatch.setattr(assets, "OrchestratorSettings", lambda: settings)
    outcome = assets.resume_stage(
        "ardp-connector", "main", job_id=job_id, backfill_engine_run_id="bf-1"
    )

    assert outcome == [], "격리된 run 이 있는데 실체화 재료를 냈다"
    revived = repo.run(bad)
    assert (revived.attempt_seq, revived.status) == (4, RunStatus.REQUESTED)
    assert revived.retry_limit == 3 + settings.max_attempt_count, (
        "새 예산이 «몇 번째까지»로 안 적혔다"
    )
    assert revived.backfill_engine_run_id == "bf-1"
    assert repo.job(job_id).status is JobStatus.RUNNING

    #: 새 예산도 유한하다 — 시도 6 에서 다시 격리된다.
    for seq in (4, 5):
        assert repo.fail(bad, status_msg="EOF", max_attempt=3, attempt_seq=seq) is False
    assert repo.fail(bad, status_msg="EOF", max_attempt=3, attempt_seq=6) is True


def test_resume_on_a_finished_stage_returns_the_materialization(db, postgres_dsn, monkeypatch):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="끝난 단계", parameters={})
    assert repo.start_job(job_id)
    (collected,) = _running(repo, job_id, "ardp-connector", ["a"])
    _complete(repo, settings, collected, f"s3://ardp/job/{job_id}/3/{collected}/a.pdf")

    monkeypatch.setattr(assets, "OrchestratorSettings", lambda: settings)
    (record,) = assets.resume_stage(
        "ardp-connector", "main", job_id=job_id, backfill_engine_run_id="bf-2"
    )

    meta = record.metadata
    assert meta["completed_runs"] == 1
    assert meta["output_uri"] == f"s3://ardp/job/{job_id}/3/{collected}/a.pdf"
    assert meta["component_versions"] == ["0.2.0"]
    #: 버전 — 코드는 콜백의 컴포넌트 버전, 데이터는 성공한 시도의 지문. 1단계라 업스트림은 없다.
    assert record.versions.code == "0.2.0"
    assert record.versions.data == assets.data_version([(collected, 1, "0.2.0")])
    assert record.versions.upstream == ()


def test_resume_reopens_a_child_stage_that_was_never_created(db, postgres_dsn, monkeypatch):
    """앞 단계는 끝났는데 배리어가 안 열린 자리 — 콜백이 하던 그대로 연다."""
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="누락", parameters={})
    assert repo.start_job(job_id)
    (extracted,) = _running(repo, job_id, "ardp-extractor", ["a"])
    #: 뒤처리 «없이» 정산만 — 배리어가 열리지 않은 상태를 만든다.
    repo.settle(
        extracted, completed=True, output_uri=f"s3://ardp/job/{job_id}/4/x/a.json", max_attempt=3
    )
    db.commit()
    assert not _stage_runs(repo, job_id, "ardp-domain-context-semantic", "semantic_analysis")

    monkeypatch.setattr(assets, "OrchestratorSettings", lambda: settings)
    assert (
        assets.resume_stage(
            "ardp-domain-context-semantic",
            "semantic_analysis",
            job_id=job_id,
            backfill_engine_run_id="bf-3",
        )
        == []
    )

    (analyze,) = _stage_runs(repo, job_id, "ardp-domain-context-semantic", "semantic_analysis")
    assert analyze.status is RunStatus.REQUESTED
    assert [e.parent_run_id for e in repo.run_edges(analyze.run_id)] == [extracted]


# ── 에셋 층의 재료 — 무엇이 새로 끝났나 ──────────────────────────────


def test_a_stage_counts_as_finished_only_when_every_latest_attempt_succeeded(db, postgres_dsn):
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="완료 판정", parameters={})
    assert repo.start_job(job_id)
    first, second = _running(repo, job_id, "ardp-extractor", ["a", "b"])

    _complete(repo, settings, first, f"s3://ardp/job/{job_id}/4/{first}/a.json")
    assert repo.stages_completed_since(None, limit=10) == [], "형제가 남았는데 끝났다고 한다"

    _complete(repo, settings, second, f"s3://ardp/job/{job_id}/4/{second}/b.json")
    rows = repo.stages_completed_since(None, limit=10)
    (extract,) = [r for r in rows if r["component_nm"] == "ardp-extractor"]
    assert extract["runs"] == 2 and len(extract["output_uris"]) == 2
    assert extract["versions"] == ["0.2.0"]
    assert extract["attempts"] == sorted([(first, 1, "0.2.0"), (second, 1, "0.2.0")]), (
        "성공한 시도의 지문 재료가 빠졌다"
    )

    #: 커서 — 마지막 완료 시각 «이후»에는 아무것도 없고, «같은 시각»은 다시 보인다 (`>=`).
    after = extract["done_at"] + timedelta(microseconds=1)
    assert repo.stages_completed_since(after, limit=10) == []
    assert repo.stages_completed_since(extract["done_at"], limit=10)

    #: 시작된 Job — 파티션 등록의 재료.
    assert job_id in [j for j, _ in repo.jobs_started_since(None, limit=10)]
    assert repo.jobs_started_since(datetime.now(UTC) + timedelta(days=1), limit=10) == []


# ── 계보 API ──────────────────────────────────────────────────────────


def test_the_lineage_api_reads_the_edges(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="API", parameters={})
    assert repo.start_job(job_id)
    (collected,) = _running(repo, job_id, "ardp-connector", ["a"])
    _complete(repo, settings, collected, f"s3://ardp/job/{job_id}/3/{collected}/a.pdf")
    (child,) = _stage_runs(repo, job_id, "ardp-extractor")

    client = TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))

    parent_view = client.get(f"/runs/{collected}/lineage").json()
    assert parent_view["downstream_run_ids"] == [child.run_id]
    assert parent_view["next_runs_state"] == "CREATED"
    assert parent_view["lineage_coverage"] == "EXPLICIT"

    child_view = client.get(f"/runs/{child.run_id}/lineage").json()
    assert child_view["upstream_run_ids"] == [collected]
    assert child_view["next_runs_state"] == "NOT_CREATED", (
        "형제가 남아 배리어가 아직인데 다른 답을 한다"
    )
    assert child_view["next_stage"] == {
        "component_nm": "ardp-domain-context-semantic",
        "module_nm": "semantic_analysis",
    }

    graph = client.get(f"/jobs/{job_id}/lineage").json()
    assert len(graph["edges"]) == 1 and graph["truncated"] is False


def test_the_document_lineage_api_pages_and_filters_on_real_sql(db, postgres_dsn) -> None:
    """`OR-IF-014` 의 문 하나 — 쪽 · `run_id` · `q` · `component` 를 «실제 SQL» 위에서 본다.

    단위 검사는 가짜 저장소라 뿌리 정렬과 `run()` 조회가 실제로 도는지를 증명하지 못한다.
    화면이 이 문 하나만 부르므로 여기서 한 번 본다.
    """
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="문서 계보", parameters={})
    assert repo.start_job(job_id)
    a, b = _running(repo, job_id, "ardp-connector", ["a", "b"])
    #: a 는 추출까지 가고, b 는 수집에서 실패한다.
    _complete(repo, settings, a, f"s3://ardp/job/{job_id}/3/{a}/a.pdf")
    for seq in (1, 2):
        assert repo.fail(b, status_msg="EOF", max_attempt=3, attempt_seq=seq) is False
        repo.mark_running(b, attempt_seq=seq + 1)
    assert repo.fail(b, status_msg="EOF", max_attempt=3, attempt_seq=3) is True
    db.commit()

    client = TestClient(create_app(settings, repo_factory=_postgres_repo(postgres_dsn)))
    path = f"/jobs/{job_id}/lineage/documents"

    body = client.get(path).json()
    assert {d["source_id"] for d in body["documents"]} == {a, b}
    assert (body["page"], body["size"], body["total"], body["total_pages"]) == (1, 20, 2, 1)
    assert body["documents_truncated"] is False and body["edges_truncated"] is False
    assert "next_cursor" not in body, "키셋은 없앴다 — 쪽 하나만 남는다"

    #: 쪽 — `total` 은 거른 뒤의 수이고 쪽 번호가 거기서 나온다.
    page2 = client.get(path, params={"size": 1, "page": 2}).json()
    assert len(page2["documents"]) == 1 and page2["total_pages"] == 2

    #: `run_id` — 목록의 `source_id` 를 그대로 되주면 그 문서 하나다. 모호함이 없다.
    one = client.get(path, params={"run_id": a}).json()
    assert [d["source_id"] for d in one["documents"]] == [a] and one["total"] == 1
    assert client.get(path, params={"run_id": b[:-1] + "0"}).status_code == 404

    #: `q` — 이름 부분일치. 없으면 404 가 아니라 «빈 목록»이다.
    found = client.get(path, params={"q": "/A.PDF"}).json()
    assert [d["source_id"] for d in found["documents"]] == [a], "대소문자를 가렸다"
    assert client.get(path, params={"q": "없는이름"}).json()["total"] == 0

    #: `component` — 그 run 이 «든» 문서만. 사슬은 자르지 않는다.
    extracted = client.get(path, params={"component": "ardp-extractor"}).json()
    assert [d["source_id"] for d in extracted["documents"]] == [a]
    assert [r["stage_id"] for r in extracted["documents"][0]["chain"]] == ["ingest", "extract"]
    assert client.get(path, params={"component": "없는-컴포넌트"}).status_code == 404

    #: 필터끼리 겹친다 — 수집에서 실패한 문서는 b 뿐이다.
    failed = client.get(path, params={"status": "FAILED"}).json()
    assert [d["source_id"] for d in failed["documents"]] == [b] and failed["total"] == 1


# ── 등록 이름이 API 까지 살아남는다 ──────────────────────────────────


def _register_named_run(repo: Transitions, db, *, name: str, source_path: str = "XM-1452") -> int:
    """con_scan_items.name 을 등록 시점에 굳혀 1단계 run 을 연다. job_id 반환."""
    connection_id = db.execute(
        "INSERT INTO ardp.con_connections (name, connection_type) VALUES (%s, %s)"
        " RETURNING connection_id",
        ("jira-lineage", "jira"),
    ).fetchone()["connection_id"]
    scan_id = db.execute(
        "INSERT INTO ardp.con_scans (connection_id, source_path) VALUES (%s, %s) RETURNING scan_id",
        (connection_id, "XM"),
    ).fetchone()["scan_id"]
    db.execute(
        "INSERT INTO ardp.con_scan_items (scan_id, source_path, name, is_selected)"
        " VALUES (%s, %s, %s, %s)",
        (scan_id, source_path, name, True),
    )

    job_id = repo.create_job(title="계보 이름", parameters={})
    repo.snapshot_sources(job_id, [scan_id])
    stage = first_stage()
    module = repo.module(stage.component_nm, stage.module_nm)
    assert module is not None
    repo.register_targets(
        job_id=job_id,
        module_id=module.module_id,
        run_type=stage.run_type,
        scan_ids=[scan_id],
        namespace=str(identity.NAMESPACE),
    )
    return job_id


def test_the_document_lineage_api_carries_the_registered_name(db, postgres_dsn) -> None:
    """RUN_FIELDS 가 input_name 을 안 실으면 DB 는 값을 갖고도 API 는 None 을 낸다."""
    repo = Transitions(db)
    job_id = _register_named_run(repo, db, name="실제 제목")
    db.commit()

    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )
    body = client.get(f"/jobs/{job_id}/lineage/documents").json()

    assert [d["source_name"] for d in body["documents"]] == ["실제 제목"]


def test_a_retry_attempt_keeps_the_registered_name(db, postgres_dsn) -> None:
    """재시도 행도 이름을 잃지 않는다 — fail() 이 새 시도로 옮기는 값 중 하나다."""
    repo = Transitions(db)
    job_id = _register_named_run(repo, db, name="재시도 제목")
    repo.activate(job_id)
    root = next(
        iter(
            repo.root_runs(
                job_id, repo.module("ardp-connector", "main").module_id, after_run_id=None, limit=1
            )
        )
    )
    repo.mark_running(root.run_id, attempt_seq=1)
    assert repo.fail(root.run_id, status_msg="EOF", max_attempt=3, attempt_seq=1) is False
    db.commit()

    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )
    body = client.get(f"/jobs/{job_id}/lineage/documents").json()

    assert [d["source_name"] for d in body["documents"]] == ["재시도 제목"]
