"""화면용 계보 — run «객체» 로 답한다 (OR-IF-014)

DB 없이 셋을 본다. 실제 SQL 은 integration-tests 가 본다.

  ① `GET /jobs/{job_id}/lineage/documents` — 뿌리(1단계 run)에서 간선을 따라 내려간 사슬.
     배리어 run 은 문서 둘이 공유한다. 커넥터 콜백의 `source_hash` 가 문서에 붙는다.
     간선이 없는 다음 단계 run 은 사슬에 «안» 들어가고 coverage 가 UNRECORDED 가 된다.
  ② `GET /jobs/{job_id}/lineage/graph` — 단계 마디 · 단계 사이 간선 수 · 팩 위치.
  ③ `GET /runs/{run_id}/lineage` 가 이웃 run 객체를 같이 준다 (필드 추가 — 옛 필드는 그대로).
  ④ ①의 옵션 — `run_id` 하나로, `q` · `component` 로 좁혀도 **문 하나**이고 사슬은 온전하다.
     쪽은 `page` · `size` · `total` · `total_pages` 다 (커넥터 `ConnectionPage` 와 한 규칙).
"""

from __future__ import annotations

import json
from contextlib import contextmanager

from ardp_handler.adapters.transitions import ModuleRef
from ardp_handler.api import create_app
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.state import Job, JobStatus, Run, RunEdge, RunStatus, RunType
from fastapi.testclient import TestClient

JOB = 7
A_IN, B_IN = "11111111-0000-5000-8000-000000000001", "11111111-0000-5000-8000-000000000002"
A_EX, B_EX = "22222222-0000-5000-8000-000000000001", "22222222-0000-5000-8000-000000000002"
SEM = "33333333-0000-5000-8000-000000000001"
REL = "44444444-0000-5000-8000-000000000001"  # 간선 없이 존재 — 007 이전의 자식 모양
BUN = "55555555-0000-5000-8000-000000000001"

MODULES = {
    ("ardp-connector", "main"): 1,
    ("ardp-extractor", "main"): 2,
    ("ardp-domain-context-semantic", "semantic_analysis"): 3,
    ("ardp-domain-context-relation", "relation_analysis"): 4,
    ("ardp-packager", "bundling"): 5,
    ("ardp-packager", "publishing"): 6,
}


def _run(
    run_id, comp, mod, status, input_uri, output_uri=None, msg=None, version=None, input_name=None
):
    return Run(
        run_id=run_id,
        job_id=JOB,
        module_id=MODULES[(comp, mod)],
        status=status,
        run_type=RunType.ONE_FILE if MODULES[(comp, mod)] <= 2 else RunType.N_FILE,
        input_uri=input_uri,
        input_name=input_name,
        output_uri=output_uri,
        status_msg=msg,
        component_id=MODULES[(comp, mod)],
        component_nm=comp,
        module_nm=mod,
        component_version=version,
        job_connection_id=9 if comp == "ardp-connector" else None,
    )


RUNS = {
    A_IN: _run(
        A_IN,
        "ardp-connector",
        "main",
        RunStatus.COMPLETED,
        "/in/a.docx",
        "s3://ardp/job/7/3/a/a.docx",
        json.dumps({"size_bytes": 10, "source_hash": "sha256:aa"}),
        input_name="계약서 초안",
    ),
    B_IN: _run(
        B_IN,
        "ardp-connector",
        "main",
        RunStatus.COMPLETED,
        "/in/b.hwp",
        "s3://ardp/job/7/3/b/b.hwp",
        "not json",
    ),
    A_EX: _run(
        A_EX,
        "ardp-extractor",
        "main",
        RunStatus.COMPLETED,
        "s3://ardp/job/7/3/a/a.docx",
        "s3://ardp/job/7/4/a/document.json",
        json.dumps({"stub": True}),
        "stub+extract-0.5.3",
    ),
    B_EX: _run(
        B_EX, "ardp-extractor", "main", RunStatus.FAILED, "s3://ardp/job/7/3/b/b.hwp", None, "boom"
    ),
    SEM: _run(
        SEM,
        "ardp-domain-context-semantic",
        "semantic_analysis",
        RunStatus.COMPLETED,
        "s3://ardp/job/7/",
        "s3://ardp/job/7/5/s/stub.json",
    ),
    REL: _run(
        REL,
        "ardp-domain-context-relation",
        "relation_analysis",
        RunStatus.COMPLETED,
        "s3://ardp/job/7/",
        "s3://ardp/job/7/5/r/stub.json",
    ),
    BUN: _run(
        BUN,
        "ardp-packager",
        "bundling",
        RunStatus.COMPLETED,
        "s3://ardp/job/7/5/r/stub.json",
        "s3://ardp/job/7/7/p/pack.json",
    ),
}


def _edge(parent, child):
    return RunEdge(
        job_id=JOB,
        parent_run_id=parent,
        parent_attempt_seq=1,
        child_run_id=child,
        child_attempt_seq=1,
        input_uri=RUNS[parent].output_uri or "",
    )


EDGES = [_edge(A_IN, A_EX), _edge(B_IN, B_EX), _edge(A_EX, SEM)]  # SEM→REL · REL→BUN 은 «없다»


class _Repo:
    def job(self, job_id):
        return Job(job_id=JOB, title="t", status=JobStatus.RUNNING) if job_id == JOB else None

    def module(self, component_nm, module_nm):
        mid = MODULES.get((component_nm, module_nm))
        return (
            ModuleRef(
                module_id=mid, module_nm=module_nm, component_id=mid, component_nm=component_nm
            )
            if mid
            else None
        )

    def job_edges(self, job_id, *, limit):
        return EDGES[:limit]

    def run_edges(self, run_id):
        return [e for e in EDGES if run_id in (e.parent_run_id, e.child_run_id)]

    def stage_counts(self, job_id):
        out = {}
        for r in RUNS.values():
            out.setdefault((r.component_nm, r.module_nm), {})
            out[(r.component_nm, r.module_nm)][r.status.value] = (
                out[(r.component_nm, r.module_nm)].get(r.status.value, 0) + 1
            )
        return out

    def root_runs(self, job_id, module_id, *, after_run_id, limit):
        roots = sorted(
            (r for r in RUNS.values() if r.module_id == module_id), key=lambda r: r.run_id
        )
        if after_run_id:
            roots = [r for r in roots if r.run_id > after_run_id]
        return roots[:limit]

    def runs_by_ids(self, job_id, run_ids):
        return [RUNS[i] for i in run_ids if i in RUNS]

    def stage_runs(self, job_id, module_id):
        return [r for r in RUNS.values() if r.module_id == module_id]

    def stage_edge_counts(self, job_id):
        return [
            {
                "parent_component_nm": "ardp-connector",
                "parent_module_nm": "main",
                "child_component_nm": "ardp-extractor",
                "child_module_nm": "main",
                "n": 2,
            },
            {
                "parent_component_nm": "ardp-extractor",
                "parent_module_nm": "main",
                "child_component_nm": "ardp-domain-context-semantic",
                "child_module_nm": "semantic_analysis",
                "n": 1,
            },
        ]

    def run(self, run_id):
        return RUNS.get(run_id)


def _client() -> TestClient:
    @contextmanager
    def factory():
        yield _Repo()

    settings = OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        handler_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )
    return TestClient(create_app(settings, repo_factory=factory))


# ── ① 문서 단위 ──────────────────────────────────────────────────────


def test_documents_follow_edges_from_the_root() -> None:
    body = _client().get(f"/jobs/{JOB}/lineage/documents").json()
    docs = {d["source_id"]: d for d in body["documents"]}
    assert set(docs) == {A_IN, B_IN}
    a = docs[A_IN]
    assert [r["module_nm"] for r in a["chain"]] == ["main", "main", "semantic_analysis"]
    assert [r["stage_id"] for r in a["chain"]] == ["ingest", "extract", "semantic"]
    assert a["source_hash"] == "sha256:aa" and a["byte_size"] == 10, (
        "커넥터 콜백의 해시가 문서에 안 붙는다"
    )
    assert a["chain"][1]["component_version"] == "stub+extract-0.5.3", "대역임이 사슬에서 안 보인다"
    assert a["chain"][1]["lineage_info"] == {"stub": True}
    #: 관계 추출 run(REL)은 있지만 간선이 없다 — 사슬에 넣지 않고 «모른다»고 답한다.
    assert REL not in {r["run_id"] for r in a["chain"]}
    assert a["status"] == "COMPLETED" and a["last_stage_id"] == "semantic"
    assert a["lineage_coverage"] == "UNRECORDED"
    b = docs[B_IN]
    assert b["source_hash"] is None and b["chain"][0]["lineage_info"] is None, (
        "JSON 이 아닌 status_msg 를 해석했다"
    )
    assert b["status"] == "FAILED" and b["last_stage_id"] == "extract"
    assert b["lineage_coverage"] == "EXPLICIT", "실패한 꼬리는 다음이 없는 것이 맞다"
    assert body["edges_truncated"] is False
    #: 쪽 형식은 다른 목록과 같다 — 화면이 한 모양만 읽는다.
    assert (body["page"], body["size"], body["total"], body["total_pages"]) == (1, 20, 2, 1)
    assert body["documents_truncated"] is False


def test_side_stages_stay_out_of_the_document_chain(monkeypatch) -> None:
    """의미 분석 → 제안 가져오기 간선이 있어도 문서 사슬에 넣지 않는다.

    넣으면 `sequence_no` 0 으로 수집보다 앞에 정렬되어 화면에 «수집 전 단계»로 그려진다.
    """
    pro = "66666666-0000-5000-8000-000000000001"
    monkeypatch.setitem(MODULES, ("ardp-governance", "proposal_import"), 17)
    monkeypatch.setitem(
        RUNS,
        pro,
        _run(
            pro,
            "ardp-governance",
            "proposal_import",
            RunStatus.COMPLETED,
            "s3://ardp/job/7/5/",
            "s3://ardp/job/7/7/g/proposal_report.json",
        ),
    )
    monkeypatch.setitem(globals(), "EDGES", [*EDGES, _edge(SEM, pro)])

    client = _client()
    body = client.get(f"/jobs/{JOB}/lineage/documents").json()
    a = next(d for d in body["documents"] if d["source_id"] == A_IN)
    assert [r["run_id"] for r in a["chain"]] == [A_IN, A_EX, SEM]
    assert a["last_stage_id"] == "semantic"

    #: run 단위 계보는 그대로 — 의미 분석의 다음 run 으로 보인다.
    run = client.get(f"/runs/{SEM}/lineage").json()
    assert pro in {r["run_id"] for r in run["downstream_runs"]}


def test_the_document_carries_the_display_name() -> None:
    """Jira 는 input_uri 가 이슈 키라 이름이 따로 없으면 화면에서 읽히지 않는다."""
    body = _client().get(f"/jobs/{JOB}/lineage/documents").json()
    docs = {d["source_id"]: d for d in body["documents"]}
    assert docs[A_IN]["source_name"] == "계약서 초안"
    assert docs[B_IN]["source_name"] is None, "013 이전에 등록된 run 은 이름이 없다"


def test_documents_page_by_number_and_filter_by_status() -> None:
    """화면은 `page` · `size` 로 읽는다. `total` 은 «거른 뒤»의 수라 쪽 번호가 맞는다."""
    client = _client()
    first = client.get(f"/jobs/{JOB}/lineage/documents", params={"size": 1}).json()
    assert [d["source_id"] for d in first["documents"]] == [A_IN]
    assert (first["page"], first["total"], first["total_pages"]) == (1, 2, 2)
    second = client.get(f"/jobs/{JOB}/lineage/documents", params={"size": 1, "page": 2}).json()
    assert [d["source_id"] for d in second["documents"]] == [B_IN]
    assert (second["page"], second["total_pages"]) == (2, 2)
    assert (
        client.get(f"/jobs/{JOB}/lineage/documents", params={"page": 99}).json()["documents"] == []
    )

    #: 거른 뒤의 수다 — 1건이면 1쪽이지 전체 2건의 쪽이 아니다.
    failed = client.get(f"/jobs/{JOB}/lineage/documents", params={"status": "FAILED"}).json()
    assert [d["source_id"] for d in failed["documents"]] == [B_IN]
    assert (failed["total"], failed["total_pages"]) == (1, 1)
    assert _client().get("/jobs/999/lineage/documents").status_code == 404


# ── ④ 문서 하나(run_id) · 이름 좁히기(q) · 컴포넌트 ──────────────────


def _documents(client, **params):
    return client.get(f"/jobs/{JOB}/lineage/documents", params=params).json()


def test_one_document_is_picked_by_its_root_run_id() -> None:
    """문서 하나는 `run_id` 로 «정확히» 고른다 — 목록의 `source_id` 를 그대로 되준다.

    이름으로 헤매지 않으므로 모호함이 없고, 「여럿이라 못 고르겠다」(409)도 없다.
    """
    client = _client()
    row = next(d for d in _documents(client)["documents"] if d["source_id"] == A_IN)
    one = _documents(client, run_id=A_IN)
    assert one["documents"] == [row]
    assert (one["total"], one["total_pages"]) == (1, 1)

    #: 뿌리가 아닌 run 은 거절한다 — 그 run 의 앞뒤는 `/runs/{run_id}/lineage` 의 일이다.
    refused = client.get(f"/jobs/{JOB}/lineage/documents", params={"run_id": A_EX})
    assert refused.status_code == 404 and "뿌리" in refused.json()["error"]
    assert (
        client.get(f"/jobs/{JOB}/lineage/documents", params={"run_id": "없는-run"}).status_code
        == 404
    )


def test_a_name_search_narrows_and_never_picks_for_you() -> None:
    """`q` 는 «좁히기»다. `in/a.docx` 와 `other/a.docx` 가 있으면 둘 다 낸다 — 고르지 않는다.

    옛 `document` 는 하나를 골라 주겠다고 약속했고 그래서 모호할 때 409 를 냈다.
    약속을 버리니 분기가 사라졌다 — 고르는 것은 화면의 일이고 `run_id` 가 그 문이다.
    """
    twin = _run(
        "11111111-0000-5000-8000-000000000009",
        "ardp-connector",
        "main",
        RunStatus.COMPLETED,
        "/other/a.docx",
        "s3://ardp/job/7/3/z/a.docx",
    )
    RUNS[twin.run_id] = twin
    try:
        client = _client()
        both = _documents(client, q="a.docx")
        assert {d["source_path"] for d in both["documents"]} == {"/in/a.docx", "/other/a.docx"}
        assert both["total"] == 2, "모호하다고 거절하지 않고 둘 다 낸다"

        #: 더 긴 조각을 주면 더 좁혀진다. 대소문자는 안 가린다.
        narrowed = _documents(client, q="/OTHER/")["documents"]
        assert [d["source_path"] for d in narrowed] == ["/other/a.docx"]
        #: 없는 이름은 «빈 목록»이지 404 가 아니다 — 검색의 결과가 0건인 것이다.
        empty = _documents(client, q="없는이름")
        #: 빈 목록도 1쪽이다 (contracts/interface.md 공통 페이지네이션).
        assert empty["documents"] == [] and (empty["total"], empty["total_pages"]) == (0, 1)
    finally:
        del RUNS[twin.run_id]


def test_component_selects_documents_without_cutting_the_chain() -> None:
    """`component` 는 사슬을 «자르는» 것이 아니라 그 run 이 든 문서를 «고르는» 것이다.

    자르면 그 run 이 무엇을 먹고 무엇을 낳았는지가 같이 사라진다. 사슬은 파이프라인
    순서라 앞뒤가 곧 그 답이고, 그래서 온전히 낸다.
    """
    client = _client()
    body = _documents(client, component="ardp-extractor")
    assert [d["source_id"] for d in body["documents"]] == [A_IN, B_IN]
    a = next(d for d in body["documents"] if d["source_id"] == A_IN)
    assert [r["run_id"] for r in a["chain"]] == [A_IN, A_EX, SEM], "사슬이 잘렸다"

    #: 모듈로 더 좁힌다 — 의미 분석을 거친 문서는 A 뿐이다 (B 는 추출에서 실패했다).
    semantic = _documents(
        client, component="ardp-domain-context-semantic", module="semantic_analysis"
    )
    assert [d["source_id"] for d in semantic["documents"]] == [A_IN]
    assert semantic["total"] == 1

    #: 필터끼리 겹쳐 쓴다 — `total` 은 둘 다 적용한 뒤의 수다.
    both = _documents(client, component="ardp-extractor", status="FAILED")
    assert [d["source_id"] for d in both["documents"]] == [B_IN] and both["total"] == 1

    #: **간선이 없는 run 은 어느 문서의 사슬에도 없다.** 관계 추출 run(REL)이 그렇고,
    #: 그래서 여기 안 나온다 — 단계별 run 전부는 `lineage/graph` 가 낸다.
    orphan = _documents(
        client, component="ardp-domain-context-relation", module="relation_analysis"
    )
    assert orphan["documents"] == [] and orphan["total"] == 0
    graph = client.get(f"/jobs/{JOB}/lineage/graph").json()
    assert REL in {r["run_id"] for n in graph["nodes"] for r in n["runs"]}

    assert (
        client.get(f"/jobs/{JOB}/lineage/documents", params={"component": "ardp-nope"}).status_code
        == 404
    )
