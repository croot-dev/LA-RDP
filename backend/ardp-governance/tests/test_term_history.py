"""변경 이력 API의 범위, 페이지 검증과 응답을 검증한다."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import repository, service
from ardp_governance.api.terms import get_service, router
from ardp_governance.api.terms_schemas import TermHistoryPage
from ardp_governance.errors import InvalidQuery, NotFound
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_route_returns_deleted_expression_snapshot():
    """삭제된 표현의 before가 응답에서 유지되고 필터가 서비스에 전달된다."""
    app = FastAPI()
    app.include_router(router)
    fake = Mock()
    fake.term_history.return_value = {
        "items": [
            {
                "change_id": 9,
                "table_nm": "gov_term_expression",
                "row_pk": "3",
                "action": "DELETE",
                "before": {"term_id": 7, "expression": "sales"},
                "after": None,
                "changed_by": "ardp",
                "changed_at": "2026-09-21T00:00:00Z",
            }
        ],
        "total": 1,
        "page": 2,
        "size": 10,
        "total_pages": 1,
    }
    app.dependency_overrides[get_service] = lambda: fake
    client = TestClient(app)
    response = client.get("/terms/7/history?page=2&size=10&expression_id=3")
    assert response.status_code == 200
    assert response.json()["items"][0]["before"]["term_id"] == 7
    fake.term_history.assert_called_once_with(7, page=2, size=10, expression_id=3)
    for query in ("page=0", "size=0", "size=201", "expression_id=0"):
        assert client.get(f"/terms/7/history?{query}").status_code == 422


def test_repository_includes_deleted_and_moved_expressions():
    """현재 표현 테이블에 의존하지 않고 before/after 소속을 모두 검사한다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"n": 0}
    conn.execute.return_value.fetchall.return_value = []
    assert repository.term_history(conn, 7, limit=20, offset=40) == ([], 0)
    sql, params = conn.execute.call_args.args
    assert "before ->> 'term_id'" in sql and "after ->> 'term_id'" in sql
    assert "table_nm = 'gov_term'" in sql and "table_nm = 'gov_term_expression'" in sql
    assert "ORDER BY changed_at DESC, change_id DESC" in sql
    assert params == {"term_id": "7", "expression_id": None, "limit": 20, "offset": 40}


def test_service_paging_and_missing_term(monkeypatch):
    """서비스가 범위를 검증하고 페이지를 offset으로 변환한다."""
    conn = Mock()

    @contextmanager
    def reading(_pool):
        yield conn

    monkeypatch.setattr(service, "reading", reading)
    monkeypatch.setattr(service.repo, "get_term", lambda *_: {"term_id": 7})
    history = Mock(return_value=([], 41))
    monkeypatch.setattr(service.repo, "term_history", history)
    subject = service.TermService(Mock())
    result = subject.term_history(7, page=3, size=20, expression_id=3)
    assert TermHistoryPage(**result).total_pages == 3
    history.assert_called_once_with(conn, 7, limit=20, offset=40, expression_id=3)
    with pytest.raises(InvalidQuery):
        subject.term_history(7, size=201)
    monkeypatch.setattr(service.repo, "get_term", lambda *_: None)
    with pytest.raises(NotFound):
        subject.term_history(7)
