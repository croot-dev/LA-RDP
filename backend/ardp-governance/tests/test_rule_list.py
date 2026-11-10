"""규칙 목록의 검색·복수 필터·정렬·페이지 검증을 확인한다."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import rules_repository as repo
from ardp_governance import rules_service
from ardp_governance.api.rules import get_service, router
from ardp_governance.errors import InvalidQuery
from fastapi import FastAPI
from fastapi.testclient import TestClient


def _client(fake):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_service] = lambda: fake
    return TestClient(app)


def _empty_page():
    return {
        "domain_cds": ["IND-A", "IND-01"],
        "items": [],
        "total": 0,
        "page": 1,
        "size": 20,
        "total_pages": 1,
    }


def test_route_passes_repeated_status_filter():
    """복수 status 가 반복 query parameter 로 서비스에 그대로 전달된다."""
    fake = Mock()
    fake.list_rules.return_value = _empty_page()
    response = _client(fake).get("/rules?status=CANDIDATE&status=ACTIVE&q=금액&term_id=7")

    assert response.status_code == 200
    assert response.json()["domain_cds"] == ["IND-A", "IND-01"]
    assert fake.list_rules.call_args.kwargs["statuses"] == ["CANDIDATE", "ACTIVE"]
    assert fake.list_rules.call_args.kwargs["q"] == "금액"
    assert fake.list_rules.call_args.kwargs["term_id"] == 7


def test_route_defaults_to_no_status_filter():
    """status 를 주지 않으면 빈 목록으로 전달되어 상태를 거르지 않는다."""
    fake = Mock()
    fake.list_rules.return_value = _empty_page()
    _client(fake).get("/rules")

    assert fake.list_rules.call_args.kwargs["statuses"] == []


def test_route_rejects_out_of_range_paging():
    """페이지 범위 밖의 요청은 라우트에서 422로 걸린다."""
    fake = Mock()
    fake.list_rules.return_value = _empty_page()
    client = _client(fake)
    for query in ("page=0", "size=0", "size=201", "term_id=0"):
        assert client.get(f"/rules?{query}").status_code == 422


def test_sort_is_not_a_query_parameter():
    """정렬 축을 요청이 고르지 못한다. 화면에 정렬 UI 가 없어 쓰이지 않는 계약이다."""
    fake = Mock()
    fake.list_rules.return_value = _empty_page()
    response = _client(fake).get("/rules?sort=pattern&order=asc")

    # 모르는 query parameter 는 무시된다. 서비스까지 새어 가지 않는지를 본다.
    assert response.status_code == 200
    assert "sort" not in fake.list_rules.call_args.kwargs
    assert "desc" not in fake.list_rules.call_args.kwargs


def test_service_rejects_unknown_status():
    """상태 어휘를 서비스가 검증한다."""
    with pytest.raises(InvalidQuery):
        rules_service.RuleService(Mock()).list_rules(statuses=["ACITVE"])


def test_service_converts_page_to_offset(monkeypatch):
    """페이지가 offset 으로 바뀌고 중복 상태가 한 번만 전달된다."""
    conn = Mock()

    @contextmanager
    def reading(_pool):
        yield conn

    monkeypatch.setattr(rules_service, "reading", reading)
    monkeypatch.setattr(rules_service, "domain_options", Mock(return_value=["IND-A", "IND-01"]))
    listing = Mock(return_value=([], 41))
    monkeypatch.setattr(rules_service.repo, "list_rules", listing)

    result = rules_service.RuleService(Mock()).list_rules(
        statuses=["ACTIVE", "ACTIVE"], page=3, size=20
    )

    assert result["total_pages"] == 3
    assert result["domain_cds"] == ["IND-A", "IND-01"]
    rules_service.domain_options.assert_called_once_with(conn, "rules")
    assert listing.call_args.kwargs["offset"] == 40
    assert listing.call_args.kwargs["limit"] == 20
    assert listing.call_args.kwargs["statuses"] == ["ACTIVE"]


def test_route_passes_subtree_filter():
    fake = Mock()
    fake.list_rules.return_value = _empty_page()
    response = _client(fake).get("/rules?domain_cd=IND-A")
    assert response.status_code == 200
    assert fake.list_rules.call_args.kwargs["domain_cd"] == "IND-A"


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
    _, total = repo.list_rules(
        conn,
        q="",
        domain_cd=domain_cd,
        rule_policy="QUALITY",
        rule_type="FORMAT",
        statuses=["ACTIVE"],
        term_id=7,
        limit=10,
        offset=20,
    )
    assert total == 3
    expected = ["IND-01", "IND-A"] if domain_cd == "IND-A" else [domain_cd]
    for call in conn.execute.call_args_list[1:]:
        sql, params = call.args
        assert params["domain_codes"] == expected
        assert "r.domain_cd = ANY(%(domain_codes)s)" in sql
        assert params["statuses"] == ["ACTIVE"]
        assert params["rule_policy"] == "QUALITY"
        assert params["rule_type"] == "FORMAT"
        assert params["term_id"] == 7


def test_repository_joins_term_and_orders_stably():
    """대상 용어를 조인하고 동순위 행의 순서를 rule_id 로 고정한다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"n": 0}
    conn.execute.return_value.fetchall.return_value = []

    repo.list_rules(
        conn,
        q="금액",
        domain_cd="SALES",
        rule_policy="QUALITY",
        rule_type="FORMAT",
        statuses=["CANDIDATE"],
        term_id=7,
        limit=20,
        offset=0,
    )

    sql, params = conn.execute.call_args.args
    assert "JOIN ardp.gov_term t ON t.term_id = r.term_id" in sql
    assert "t.term_nm ILIKE %(q)s" in sql
    assert "r.status = ANY(%(statuses)s)" in sql
    assert "ORDER BY r.updated_at DESC, r.rule_id DESC" in sql
    assert params["statuses"] == ["CANDIDATE"]
    assert params["q"] == "%금액%"


def test_repository_omits_status_clause_when_unfiltered():
    """상태 필터가 비면 그 조건 자체가 SQL 에 들어가지 않는다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"n": 0}
    conn.execute.return_value.fetchall.return_value = []

    repo.list_rules(
        conn,
        q="",
        domain_cd="",
        rule_policy="",
        rule_type="",
        statuses=[],
        term_id=None,
        limit=20,
        offset=0,
    )

    sql, params = conn.execute.call_args.args
    where = sql.split("WHERE")[1].split("ORDER BY")[0]
    assert where.strip() == "TRUE"
    assert params == {"limit": 20, "offset": 0}
