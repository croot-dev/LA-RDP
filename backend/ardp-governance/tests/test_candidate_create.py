"""후보 등록이 상태·출처·근거를 고정하는지 검증한다."""

import os
from contextlib import contextmanager
from unittest.mock import Mock
from uuid import uuid4

import pytest
from ardp_governance import proposal_import, repository
from ardp_governance.api import candidates, problem
from ardp_governance.db import create_pool
from ardp_governance.proposals import FORMAT, EvidenceIn, ProposalBatch, TermProposal
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

RUN_ID = "0193a5c1-0000-7000-8000-000000000001"
EVIDENCE = [{"ref_type": "doc", "ref_id": "s3://ardp/doc.pdf"}]
TERM = {"key": "term-1", "domain_cd": "COMMON", "term_nm": "매출액", "description": "설명"}


def test_evidence_is_required():
    """근거 없는 후보는 왜 제안됐는지 답할 수 없다."""
    with pytest.raises(ValidationError):
        TermProposal(**TERM, evidence=[])


def test_confidence_stays_within_zero_and_one():
    with pytest.raises(ValidationError):
        EvidenceIn(ref_type="doc", ref_id="s3://x", ref_confidence=1.5)


def test_term_is_inserted_as_agent_candidate():
    conn = Mock()
    repository.insert_candidate_term(
        conn, domain_cd="COMMON", term_nm="매출액", description="설명", run_id=RUN_ID
    )
    sql, params = conn.execute.call_args.args
    assert "'CANDIDATE'" in sql and "'AGENT'" in sql
    # source_ref 는 run_id 다 — AGENT 면 그 추론을 낸 run (004 §3).
    assert params == ("COMMON", "매출액", "설명", RUN_ID)


def test_expression_is_inserted_as_agent_candidate():
    conn = Mock()
    repository.insert_candidate_expression(
        conn, term_id=7, expression="sales", expression_type="SYNONYM", run_id=RUN_ID
    )
    sql, params = conn.execute.call_args.args
    assert "'CANDIDATE'" in sql and "'AGENT'" in sql
    assert params == (7, "sales", "SYNONYM", RUN_ID)


def test_evidence_points_at_exactly_one_target():
    """표의 CHECK 가 요구하는 대로 대상 하나만 채운다."""
    conn = Mock()
    repository.insert_evidence(
        conn,
        term_id=7,
        run_id=RUN_ID,
        ref_type="doc",
        ref_id="s3://ardp/doc.pdf",
        ref_reason="표 머리글에서 반복",
        ref_confidence=0.87,
    )
    params = conn.execute.call_args.args[1]
    assert params == (7, None, None, RUN_ID, "doc", "s3://ardp/doc.pdf", "표 머리글에서 반복", 0.87)


def test_request_preserves_evidence_for_import():
    request = TermProposal(**TERM, evidence=EVIDENCE)
    assert [item.model_dump() for item in request.evidence] == [
        {
            "ref_type": "doc",
            "ref_id": "s3://ardp/doc.pdf",
            "ref_reason": None,
            "ref_confidence": None,
        }
    ]


def _batch(batch_id=RUN_ID):
    return {
        "format": FORMAT,
        "batch_id": batch_id,
        "proposed_by": "domain-agent:test",
        "base_policy_version": "unknown-test-version",
        "terms": [
            {
                **TERM,
                "key": "parent",
                "domain_cd": "IND-A",
                "term_nm": f"parent-{batch_id}",
                "evidence": EVIDENCE,
            },
            {
                **TERM,
                "key": "child",
                "domain_cd": "IND-01",
                "term_nm": f"child-{batch_id}",
                "parent": {"key": "parent"},
                "evidence": EVIDENCE,
            },
        ],
        "expressions": [
            {
                "term": {"key": "child"},
                "expression": "test-alias",
                "expression_type": "SYNONYM",
                "evidence": EVIDENCE,
            }
        ],
        "rules": [
            {
                "term": {"key": "child"},
                "domain_cd": "IND-01",
                "rule_nm": f"rule-{batch_id}",
                "rule_policy": "STANDARD",
                "rule_type": "REQUIRED",
                "description": "test rule",
                "evidence": EVIDENCE,
            }
        ],
    }


def _client(pool):
    app = FastAPI()
    app.include_router(candidates.router)
    problem.install(app)
    app.dependency_overrides[candidates.get_pool] = lambda: pool
    return TestClient(app)


@pytest.fixture
def route(monkeypatch):
    conn = Mock()

    @contextmanager
    def connection():
        yield conn

    pool = Mock(connection=connection)
    importer = Mock(
        return_value=proposal_import.ImportReport(
            batch_id=RUN_ID,
            applied=True,
            warnings=["base version warning"],
            outcomes=[proposal_import.Outcome("term", "IND-01/test", "created", 7)],
        )
    )
    monkeypatch.setattr(proposal_import, "apply", importer)
    with _client(pool) as client:
        yield client, importer, conn


@pytest.mark.parametrize("dry_run", [False, True])
def test_route_passes_the_complete_batch_to_apply(route, dry_run):
    client, importer, conn = route
    importer.return_value.applied = not dry_run
    response = client.post(f"/candidates?dry_run={str(dry_run).lower()}", json=_batch())
    assert response.status_code == 200
    passed_conn, batch = importer.call_args.args
    assert passed_conn is conn
    assert isinstance(batch, ProposalBatch)
    assert batch.model_dump(mode="json") == ProposalBatch.model_validate(_batch()).model_dump(
        mode="json"
    )
    assert importer.call_args.kwargs == {"actor": "agent:domain-agent:test", "dry_run": dry_run}
    conn.transaction.assert_not_called()  # apply must own commit/rollback
    body = response.json()
    assert body["applied"] is not dry_run
    assert body["dry_run"] is dry_run
    assert body["warnings"] == ["base version warning"]
    assert body["outcomes"][0]["id"] == 7
    assert body["counts"] == {"term": {"created": 1, "skipped": 0, "rejected": 0}}


def test_route_reports_all_rejections_with_http_400(route):
    client, importer, _ = route
    importer.return_value.applied = False
    importer.return_value.outcomes += [
        proposal_import.Outcome("expression", "alias", "rejected", reason="unknown term"),
        proposal_import.Outcome("rule", "rule", "rejected", reason="unknown policy"),
    ]
    response = client.post("/candidates", json=_batch())
    assert response.status_code == 400
    assert response.json()["applied"] is False
    assert [item["reason"] for item in response.json()["outcomes"][1:]] == [
        "unknown term",
        "unknown policy",
    ]


@pytest.mark.parametrize(
    "invalid", ["format", "batch_id", "evidence", "reference", "duplicate_key"]
)
def test_invalid_batches_never_reach_apply(route, invalid):
    client, importer, _ = route
    body = _batch()
    if invalid in {"format", "batch_id"}:
        body[invalid] = "invalid"
    elif invalid == "evidence":
        body["terms"][0]["evidence"] = []
    elif invalid == "reference":
        body["rules"][0]["term"] = {"key": "missing"}
    else:
        body["terms"].append(body["terms"][0])
    response = client.post("/candidates", json=body)
    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"
    importer.assert_not_called()


def test_old_individual_routes_are_removed(route):
    client, importer, _ = route
    for path in ("/candidates/terms", "/candidates/terms/7/expressions"):
        assert client.post(path, json={}).status_code == 404
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]) == {"/candidates", "/candidates/{candidate_type}/{subject_id}"}
    assert schema["paths"]["/candidates"]["post"]["requestBody"]["content"]["application/json"][
        "schema"
    ] == {"$ref": "#/components/schemas/ProposalBatch"}
    importer.assert_not_called()


@pytest.fixture
def candidate_database():
    """apply가 실제 commit하므로 전용 DB에서 실행하고 생성한 묶음만 정리한다."""
    dsn = os.environ.get("ARDP_GOVERNANCE_TEST_DSN")
    if not dsn:
        pytest.skip("ARDP_GOVERNANCE_TEST_DSN is not configured")
    pool = create_pool(dsn)
    batch = _batch(str(uuid4()))
    try:
        with _client(pool) as client:
            yield client, pool, batch
    finally:
        try:
            with pool.connection() as conn:
                conn.execute(
                    "DELETE FROM ardp.gov_rule WHERE source_ref = %s", (batch["batch_id"],)
                )
                conn.execute(
                    "DELETE FROM ardp.gov_term WHERE source_ref = %s", (batch["batch_id"],)
                )
        finally:
            pool.close()


@pytest.mark.parametrize("mode", ["apply", "dry_run", "reject"])
def test_http_import_commits_or_rolls_back_the_whole_batch(candidate_database, mode):
    client, pool, batch = candidate_database
    if mode == "reject":
        batch["rules"][0]["rule_policy"] = "NO_SUCH_POLICY"
    response = client.post("/candidates", params={"dry_run": mode == "dry_run"}, json=batch)
    assert response.status_code == (400 if mode == "reject" else 200)
    report = response.json()
    assert report["applied"] is (mode == "apply")
    assert report["warnings"]  # unknown base version is not a rejection
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT status, origin, source_ref, updated_by FROM ardp.gov_term"
            " WHERE source_ref = %(id)s"
            " UNION ALL SELECT status, origin, source_ref, updated_by FROM ardp.gov_term_expression"
            " WHERE source_ref = %(id)s"
            " UNION ALL SELECT status, origin, source_ref, updated_by FROM ardp.gov_rule"
            " WHERE source_ref = %(id)s",
            {"id": batch["batch_id"]},
        ).fetchall()
        evidence = conn.execute(
            "SELECT count(*) AS n FROM ardp.gov_evidence WHERE run_id = %s", (batch["batch_id"],)
        ).fetchone()["n"]
        if mode != "apply":
            assert rows == [] and evidence == 0
            return
        assert len(rows) == evidence == 4
        assert all(
            row
            == {
                "status": "CANDIDATE",
                "origin": "AGENT",
                "source_ref": batch["batch_id"],
                "updated_by": "agent:domain-agent:test",
            }
            for row in rows
        )
        child = conn.execute(
            "SELECT parent_term_id FROM ardp.gov_term WHERE term_nm = %s",
            (batch["terms"][1]["term_nm"],),
        ).fetchone()
        assert child["parent_term_id"] == report["outcomes"][0]["id"]
    repeated = client.post("/candidates", json=batch)
    assert repeated.status_code == 200
    assert repeated.json()["applied"]
    assert len(repeated.json()["outcomes"]) == 4
    assert all(item["result"] == "skipped" for item in repeated.json()["outcomes"])


@pytest.mark.parametrize(
    "query",
    ["status=PENDING", "candidate_type=UNKNOWN", "page=0", "size=201", "job_id=0", "job_id=abc"],
)
def test_candidate_list_validates_filters_before_database_access(route, query):
    client, _, conn = route
    assert client.get(f"/candidates?{query}").status_code == 422
    conn.execute.assert_not_called()


def test_candidate_list_combines_types_and_filters_descendant_domains(candidate_database):
    client, pool, batch = candidate_database
    assert client.post("/candidates", json=batch).status_code == 200
    # 표현 자체의 이름에 없어도 대상 용어명으로 검색한다.
    params = {"q": batch["batch_id"], "domain_cd": "IND-A", "size": 2}
    first = client.get("/candidates", params=params)
    assert first.status_code == 200
    first = first.json()
    second = client.get("/candidates", params={**params, "page": 2}).json()
    assert first["total"] == 4
    assert first["total_pages"] == 2
    items = first["items"] + second["items"]
    assert len({(row["candidate_type"], row["subject_id"]) for row in items}) == 4
    assert {row["candidate_type"] for row in items} == {"TERM", "EXPRESSION", "RULE"}
    with pool.connection() as conn:
        for row in items:
            table = {
                "TERM": "gov_term",
                "EXPRESSION": "gov_term_expression",
                "RULE": "gov_rule",
            }[row["candidate_type"]]
            inserted = conn.execute(
                "SELECT min(changed_at) AS at FROM ardp.gov_change_log"
                " WHERE table_nm = %s AND row_pk = %s AND action = 'INSERT'",
                (table, str(row["subject_id"])),
            ).fetchone()["at"]
            assert row["proposed_at"] == inserted.isoformat().replace("+00:00", "Z")
    assert first["counts"] == {"CANDIDATE": 4, "ACTIVE": 0, "REJECTED": 0, "INACTIVE": 0}
    expressions = client.get(
        "/candidates", params={**params, "candidate_type": "EXPRESSION"}
    ).json()
    assert expressions["total"] == expressions["counts"]["CANDIDATE"] == 1
    assert expressions["items"][0]["target_term_nm"] == batch["terms"][1]["term_nm"]
    assert client.get("/candidates", params={**params, "domain_cd": "TEC-3"}).json()["total"] == 0


def test_candidate_review_counts_and_evidence_remain_after_approval(candidate_database):
    from ardp_governance.service import TermService

    client, pool, batch = candidate_database
    imported = client.post("/candidates", json=batch).json()
    term_id = imported["outcomes"][0]["id"]
    proposed_at = client.get(f"/candidates/TERM/{term_id}").json()["proposed_at"]
    TermService(pool).change_term_status(term_id, "ACTIVE", "확인 완료")
    query = {"q": batch["batch_id"], "status": "ACTIVE"}
    listing = client.get("/candidates", params=query).json()
    assert listing["total"] == 1
    assert listing["counts"]["CANDIDATE"] == 3
    assert listing["counts"]["ACTIVE"] == 1
    assert listing["items"][0]["proposed_at"] == proposed_at
    detail = client.get(f"/candidates/TERM/{term_id}").json()
    assert detail["review_comment"] == "확인 완료"
    assert detail["status"] == "ACTIVE"
    assert detail["proposed_at"] == proposed_at
    assert detail["updated_at"] != proposed_at
    assert detail["evidence_count"] == 1
    assert detail["evidences"][0]["run_id"] == batch["batch_id"]
    assert detail["evidences"][0]["ref_id"] == EVIDENCE[0]["ref_id"]
    assert (
        client.get(f"/candidates/TERM/{term_id}", params={"evidence_page": 2}).json()["evidences"]
        == []
    )
    for result in imported["outcomes"]:
        if result["kind"] not in {"expression", "rule"}:
            continue
        detail = client.get(f"/candidates/{result['kind'].upper()}/{result['id']}")
        assert detail.status_code == 200
        detail = detail.json()
        assert detail["target_term_status"] == "CANDIDATE"
        assert detail["evidences"][0]["ref_type"] == "doc"
        if result["kind"] == "expression":
            assert detail["expression_type"] == "SYNONYM"
        else:
            assert detail["rule_type"] == "REQUIRED"
    assert client.get("/candidates/TERM/9223372036854775807").status_code == 404


def test_job_filter_matches_evidence_paths_without_duplicating_candidates(candidate_database):
    from ardp_governance.service import TermService

    client, pool, batch = candidate_database

    def evidence(job_id, block):
        return {"ref_type": "block", "ref_id": f"s3://ardp/job/{job_id}/4/run/blocks.jsonl#{block}"}

    # 동일 Job 근거가 여러 개여도 한 후보로 집계하고, 여러 Job이 공유할 수도 있다.
    batch["terms"][0]["evidence"] = [evidence(204, "b1"), evidence(204, "b2"), evidence(205, "b3")]
    batch["terms"][1]["evidence"] = [evidence(2040, "b1")]
    batch["expressions"][0]["evidence"] = [evidence(204, "b4")]
    # 본문이나 fragment에 Job 경로가 포함된 것만으로 연결하지 않는다.
    batch["rules"][0]["evidence"] = [{"ref_type": "doc", "ref_id": "s3://ardp/doc.pdf#job/204/"}]
    imported = client.post("/candidates", json=batch).json()
    term_id = imported["outcomes"][0]["id"]
    query = {"q": batch["batch_id"], "job_id": 204}
    response = client.get("/candidates", params=query)
    assert response.status_code == 200
    listing = response.json()
    assert listing["total"] == listing["counts"]["CANDIDATE"] == 2
    assert {item["candidate_type"] for item in listing["items"]} == {"TERM", "EXPRESSION"}
    # Job 선택지는 페이지·유형·상태·검색어·선택한 Job에 의해 사라지지 않는다.
    assert {"204", "205", "2040"} <= set(listing["job_ids"])
    assert listing["job_ids"] == sorted(listing["job_ids"], key=int, reverse=True)
    for params in (
        {**query, "size": 1, "page": 2},
        {**query, "candidate_type": "RULE"},
        {"q": "no-match-" + batch["batch_id"], "status": "ACTIVE", "domain_cd": "TEC-3"},
    ):
        assert client.get("/candidates", params=params).json()["job_ids"] == listing["job_ids"]
    assert client.get("/candidates", params={**query, "job_id": 2040}).json()["total"] == 1
    assert client.get("/candidates", params={**query, "job_id": 999}).json()["total"] == 0
    assert (
        client.get("/candidates", params={**query, "candidate_type": "RULE"}).json()["total"] == 0
    )
    detail = client.get(f"/candidates/TERM/{term_id}").json()
    assert detail["job_ids"] == ["204", "205"]
    assert [row["job_id"] for row in detail["evidences"]] == ["204", "204", "205"]
    TermService(pool).change_term_status(term_id, "ACTIVE", "Job별 검토")
    listing = client.get("/candidates", params=query).json()
    assert listing["total"] == listing["counts"]["CANDIDATE"] == 1
    assert listing["counts"]["ACTIVE"] == 1
    # Job이 없는 후보도 전체 조회에서는 계속 보인다.
    assert client.get("/candidates", params={"q": batch["batch_id"]}).json()["total"] == 3
