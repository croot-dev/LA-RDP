"""용어 목록의 복수 상태 필터를 확인한다."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import repository as repo
from ardp_governance import service
from ardp_governance.api.terms import get_service, router
from ardp_governance.errors import InvalidQuery
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _client(fake):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: fake
    return TestClient(app)


def _empty_page():
    return {"domain_cds": ["IND-A", "IND-01"], "items": [], "total": 0, "page": 1, "size": 20}


def test_route_passes_repeated_status_filter():
    """복수 status 가 반복 query parameter 로 서비스에 그대로 전달된다."""
    fake = Mock()
    fake.list_terms.return_value = _empty_page()
    response = _client(fake).get("/terms?status=ACTIVE&status=REJECTED")

    assert response.status_code == 200
    assert response.json()["domain_cds"] == ["IND-A", "IND-01"]
    assert fake.list_terms.call_args.kwargs["statuses"] == ["ACTIVE", "REJECTED"]


def test_route_defaults_to_no_status_filter():
    """status 를 주지 않으면 빈 목록으로 전달되어 상태를 거르지 않는다."""
    fake = Mock()
    fake.list_terms.return_value = _empty_page()
    _client(fake).get("/terms")

    assert fake.list_terms.call_args.kwargs["statuses"] == []


def test_route_passes_subtree_filter():
    fake = Mock()
    fake.list_terms.return_value = _empty_page()
    response = _client(fake).get("/terms?domain_cd=IND-A")
    assert response.status_code == 200
    assert fake.list_terms.call_args.kwargs["domain_cd"] == "IND-A"


def test_service_rejects_unknown_status():
    """상태 어휘를 서비스가 검증한다."""
    with pytest.raises(InvalidQuery):
        service.TermService(Mock()).list_terms(statuses=["ACITVE"])


def test_service_passes_each_status_once(monkeypatch):
    """중복 상태가 한 번만 전달된다."""
    conn = Mock()

    @contextmanager
    def reading(_pool):
        yield conn

    monkeypatch.setattr(service, "reading", reading)
    monkeypatch.setattr(service, "domain_options", Mock(return_value=["IND-A", "IND-01"]))
    listing = Mock(return_value=([], 0))
    monkeypatch.setattr(service.repo, "list_terms", listing)

    result = service.TermService(Mock()).list_terms(statuses=["ACTIVE", "ACTIVE", "INACTIVE"])

    assert listing.call_args.kwargs["statuses"] == ["ACTIVE", "INACTIVE"]
    assert result["domain_cds"] == ["IND-A", "IND-01"]
    service.domain_options.assert_called_once_with(conn, "terms")


@pytest.mark.parametrize("domain_cd", ["IND-A", "IND-01110", "COMMON"])
def test_repository_applies_domain_scope_to_count_and_page(domain_cd):
    conn = Mock()
    conn.execute.side_effect = [
        Mock(
            fetchall=Mock(
                return_value=[
                    {"domain_cd": code} for code in ["IND-A", "IND-01", "IND-01110", "COMMON"]
                ]
            )
        ),
        Mock(fetchone=Mock(return_value={"n": 3})),
        Mock(fetchall=Mock(return_value=[])),
    ]
    _, total = repo.list_terms(
        conn,
        q="",
        domain_cd=domain_cd,
        statuses=["ACTIVE"],
        sort="updated_at",
        desc=True,
        limit=10,
        offset=20,
    )
    assert total == 3
    expected = ["IND-01", "IND-A"] if domain_cd == "IND-A" else [domain_cd]
    for call in conn.execute.call_args_list[1:]:
        sql, params = call.args
        assert params["domain_codes"] == expected
        assert "t.domain_cd = ANY(%(domain_codes)s)" in sql
        assert params["statuses"] == ["ACTIVE"]


def test_repository_filters_by_any_status():
    """상태 목록이 `ANY` 조건 하나로 SQL 에 들어간다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"n": 0}
    conn.execute.return_value.fetchall.return_value = []

    repo.list_terms(
        conn,
        q="",
        domain_cd="",
        statuses=["ACTIVE", "INACTIVE"],
        sort="updated_at",
        desc=True,
        limit=20,
        offset=0,
    )

    sql, params = conn.execute.call_args.args
    assert "t.status = ANY(%(statuses)s)" in sql
    assert params["statuses"] == ["ACTIVE", "INACTIVE"]


def test_repository_omits_status_clause_when_unfiltered():
    """상태 필터가 비면 그 조건 자체가 SQL 에 들어가지 않는다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"n": 0}
    conn.execute.return_value.fetchall.return_value = []

    repo.list_terms(
        conn,
        q="",
        domain_cd="",
        statuses=[],
        sort="updated_at",
        desc=True,
        limit=20,
        offset=0,
    )

    sql, params = conn.execute.call_args.args
    assert "t.status" not in sql.split("ORDER BY")[0].split("FROM ardp.gov_term t")[1]
    assert params == {"limit": 20, "offset": 0}
