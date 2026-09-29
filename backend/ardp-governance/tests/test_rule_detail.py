"""상세·근거·이력 응답과, 생성·수정 경로가 없음을 확인한다."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import rules_repository as repo
from ardp_governance import rules_service
from ardp_governance.api.rules import get_service, router
from ardp_governance.errors import NotFound
from fastapi import FastAPI
from fastapi.testclient import TestClient

_RULE = {
    "rule_id": 1,
    "domain_cd": "SALES",
    "rule_nm": "금액 형식",
    "description": "금액은 소수점 두 자리",
    "rule_policy": "QUALITY",
    "rule_type": "FORMAT",
    "pattern": r"^\d+\.\d{2}$",
    "term_id": 7,
    "term_nm": "거래금액",
    "term_status": "ACTIVE",
    "status": "CANDIDATE",
    "origin": "AGENT",
    "source_ref": "9f1c6c1e-0000-4000-8000-000000000000",
    "review_comment": None,
    "reviewed_by": None,
    "reviewed_at": None,
    "updated_at": "2026-09-21T00:00:00Z",
    "updated_by": "ardp",
}


def _client(fake):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: fake
    return TestClient(app)


def test_detail_carries_target_term_and_pattern():
    """상세가 대상 용어와 검사식, 출처 지목을 함께 싣는다."""
    fake = Mock()
    fake.get_rule.return_value = _RULE
    body = _client(fake).get("/rules/1").json()

    assert body["term_nm"] == "거래금액"
    assert body["term_status"] == "ACTIVE"
    assert body["pattern"] == r"^\d+\.\d{2}$"
    assert body["source_ref"] == "9f1c6c1e-0000-4000-8000-000000000000"


def test_detail_omits_evidences_and_history():
    """근거와 이력은 상세에 담지 않고 별도 경로로 조회한다."""
    fake = Mock()
    fake.get_rule.return_value = _RULE
    body = _client(fake).get("/rules/1").json()

    assert "evidences" not in body
    assert "history" not in body


def test_pattern_may_be_absent():
    """REQUIRED 처럼 검사식이 없는 유형도 상세가 받는다."""
    fake = Mock()
    fake.get_rule.return_value = {**_RULE, "rule_type": "REQUIRED", "pattern": None}

    assert _client(fake).get("/rules/1").json()["pattern"] is None


def test_evidence_page_shape():
    """근거 응답이 ref_type·ref_id·ref_reason·ref_confidence 를 싣는다."""
    fake = Mock()
    fake.evidences.return_value = {
        "items": [
            {
                "evidence_id": 3,
                "rule_id": 1,
                "run_id": "9f1c6c1e-0000-4000-8000-000000000000",
                "ref_type": "BLOCK",
                "ref_id": "doc-12#3",
                "ref_reason": "표의 금액 열이 두 자리로 적혀 있다",
                "ref_confidence": 0.875,
                "updated_at": "2026-09-21T00:00:00Z",
                "updated_by": "ardp",
            }
        ],
        "total": 1,
        "page": 1,
        "size": 20,
        "total_pages": 1,
    }
    body = _client(fake).get("/rules/1/evidences").json()

    assert body["items"][0]["ref_confidence"] == 0.875
    assert body["items"][0]["ref_id"] == "doc-12#3"


def test_agent_rule_without_evidence_is_an_empty_page():
    """근거가 없는 AGENT 데이터도 오류가 아니라 빈 페이지로 답한다."""
    fake = Mock()
    fake.evidences.return_value = {
        "items": [],
        "total": 0,
        "page": 1,
        "size": 20,
        "total_pages": 1,
    }
    response = _client(fake).get("/rules/1/evidences")

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_history_route_paging():
    """이력 조회가 페이지 인자를 전달하고 범위 밖 요청을 422로 막는다."""
    fake = Mock()
    fake.history.return_value = {
        "items": [
            {
                "change_id": 9,
                "table_nm": "gov_rule",
                "row_pk": "1",
                "action": "UPDATE",
                "changed_columns": ["status"],
                "before": {"status": "CANDIDATE"},
                "after": {"status": "ACTIVE"},
                "changed_by": "ardp",
                "changed_at": "2026-09-21T00:00:00Z",
            }
        ],
        "total": 1,
        "page": 2,
        "size": 10,
        "total_pages": 1,
    }
    client = _client(fake)
    body = client.get("/rules/1/history?page=2&size=10").json()

    assert body["items"][0]["after"]["status"] == "ACTIVE"
    fake.history.assert_called_once_with(1, page=2, size=10)
    for query in ("page=0", "size=0", "size=201"):
        assert client.get(f"/rules/1/history?{query}").status_code == 422


def test_repository_history_covers_rule_master_only():
    """이력 범위가 gov_rule 로 한정되고 최신순으로 정렬된다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"n": 0}
    conn.execute.return_value.fetchall.return_value = []

    assert repo.rule_history(conn, 1, limit=20, offset=0) == ([], 0)

    sql, params = conn.execute.call_args.args
    assert "table_nm = 'gov_rule'" in sql
    assert "gov_evidence" not in sql
    assert "ORDER BY changed_at DESC, change_id DESC" in sql
    assert params["rule_id"] == "1"


def test_missing_rule_blocks_evidences_and_history(monkeypatch):
    """없는 규칙의 근거·이력 조회는 빈 목록이 아니라 404 다."""
    conn = Mock()

    @contextmanager
    def reading(_pool):
        yield conn

    monkeypatch.setattr(rules_service, "reading", reading)
    monkeypatch.setattr(rules_service.repo, "rule_exists", lambda *_: False)
    subject = rules_service.RuleService(Mock())

    with pytest.raises(NotFound):
        subject.evidences(1)
    with pytest.raises(NotFound):
        subject.history(1)


def test_no_create_or_edit_route_is_exposed():
    """직접 생성 POST 와 내용 수정 PATCH 가 사용자 경로에 없다."""
    paths = {(route.path, method) for route in router.routes for method in route.methods}

    assert ("/rules", "POST") not in paths
    assert not [path for path, method in paths if method == "PATCH"]
    assert not [path for path, method in paths if method == "PUT"]
    assert ("/rules/{rule_id}/status", "POST") in paths
