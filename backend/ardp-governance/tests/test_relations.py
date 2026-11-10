"""관계 탐색 요청 검증과 실제 저장 참조에 대한 격리 DB 검사."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import domain_options, domain_scope
from ardp_governance import relations_repository as repo
from ardp_governance.api import problem
from ardp_governance.api.relations import get_pool, router
from ardp_governance.errors import NotFound
from fastapi import FastAPI
from fastapi.testclient import TestClient
from psycopg.rows import dict_row


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(router)
    problem.install(app)

    @contextmanager
    def connection():
        yield Mock()

    pool = Mock()
    pool.connection = connection
    app.dependency_overrides[get_pool] = lambda: pool
    graph = Mock(
        return_value={"nodes": [], "edges": [], "truncated": False, "limit": 80, "focus_id": None}
    )
    monkeypatch.setattr(repo, "relation_graph", graph)
    with TestClient(app) as http:
        yield http, graph


def test_route_passes_search_subtree_repeated_status_and_focus(client):
    http, graph = client
    response = http.get(
        "/relations?q=%20request%20&domain_cd=TEC-3&status=ACTIVE&status=CANDIDATE"
        "&focus=term:12&limit=120"
    )
    assert response.status_code == 200
    assert graph.call_args.kwargs == {
        "q": "request",
        "domain_cd": "TEC-3",
        "statuses": ["ACTIVE", "CANDIDATE"],
        "focus_id": "term:12",
        "limit": 120,
    }


@pytest.mark.parametrize(
    "query", ["limit=501", "limit=0", "status=UNKNOWN", "focus=term:0", "focus=unknown:1"]
)
def test_route_rejects_invalid_query(client, query):
    http, graph = client
    response = http.get("/relations?" + query)
    assert response.status_code == 422
    graph.assert_not_called()


def test_route_missing_focus_is_problem_response(client):
    http, graph = client
    graph.side_effect = NotFound("No object")
    response = http.get("/relations?focus=term:999")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


@pytest.fixture
def graph_db(domain_db, monkeypatch):
    conn, table = domain_db
    namespace = table.split(".")[0]
    conn.row_factory = dict_row
    conn.execute(f"""
        CREATE TABLE {namespace}.gov_term (
            term_id bigint PRIMARY KEY, term_nm text, description text, domain_cd text,
            status text, origin text, parent_term_id bigint
        );
        CREATE TABLE {namespace}.gov_term_expression (
            expression_id bigint PRIMARY KEY, term_id bigint, expression text,
            expression_type text, status text, origin text
        );
        CREATE TABLE {namespace}.gov_rule (
            rule_id bigint PRIMARY KEY, rule_nm text, description text, domain_cd text,
            status text, origin text, term_id bigint, rule_policy text, rule_type text
        );
        INSERT INTO {table} (domain_cd, domain_nm, description) VALUES
            ('IND-A', 'Domain', ''), ('IND-01', 'Child domain', ''),
            ('IND-02', 'Peer domain', ''), ('IND-03', 'Empty domain', ''),
            ('TEC-1', 'Unrelated domain', '');
        INSERT INTO {namespace}.gov_term VALUES
            (1, 'Parent term', '', 'IND-01', 'ACTIVE', 'LEGACY', NULL),
            (2, 'Child term', 'Search needle', 'IND-01', 'INACTIVE', 'AGENT', 1),
            (3, 'Unrelated term', '', 'TEC-1', 'ACTIVE', 'EXPERT', NULL),
            (4, 'Literal % value', '', 'IND-02', 'ACTIVE', 'LEGACY', NULL),
            (5, 'Candidate term', '', 'IND-01', 'CANDIDATE', 'AGENT', 1);
        INSERT INTO {namespace}.gov_term_expression VALUES
            (11, 2, 'Child alias', 'SYNONYM', 'ACTIVE', 'AGENT'),
            (12, 5, 'Candidate alias', 'SYNONYM', 'ACTIVE', 'AGENT'),
            (13, 1, 'Candidate synonym', 'SYNONYM', 'CANDIDATE', 'AGENT');
        INSERT INTO {namespace}.gov_rule VALUES
            (21, 'Child rule', '', 'IND-01', 'INACTIVE', 'AGENT', 2, 'QUALITY', 'KEYWORD'),
            (22, 'Domain rule', '', 'IND-01', 'ACTIVE', 'EXPERT', NULL, 'QUALITY', 'KEYWORD'),
            (23, 'Unrelated rule', '', 'TEC-1', 'ACTIVE', 'EXPERT', 3, 'QUALITY', 'KEYWORD'),
            (24, 'Candidate rule', '', 'IND-01', 'CANDIDATE', 'AGENT', 1, 'QUALITY', 'KEYWORD');
    """)
    monkeypatch.setattr(
        domain_options, "_SQL", domain_options._SQL.replace("ardp.", namespace + ".")
    )
    monkeypatch.setattr(repo, "_NODES_SQL", repo._NODES_SQL.replace("ardp.", namespace + "."))
    monkeypatch.setattr(
        domain_scope,
        "_DOMAIN_CODES_SQL",
        domain_scope._DOMAIN_CODES_SQL.replace("ardp.", namespace + "."),
    )

    def graph(**kwargs):
        return repo.relation_graph(
            conn,
            **{"q": "", "domain_cd": "", "statuses": [], "focus_id": None, "limit": 80, **kwargs},
        )

    return conn, namespace, graph


def test_default_shows_registered_objects_and_actual_fk_edges_without_empty_domains(graph_db):
    _, _, graph = graph_db
    result = graph()
    ids = {node["id"] for node in result["nodes"]}
    assert {"term:1", "term:2", "expression:11", "rule:21", "rule:22", "domain:IND-01"} <= ids
    assert "domain:IND-03" not in ids
    assert not result["truncated"]
    edges = {(edge["kind"], edge["source"], edge["target"]) for edge in result["edges"]}
    assert {
        ("domain_parent", "domain:IND-A", "domain:IND-01"),
        ("domain_term", "domain:IND-01", "term:2"),
        ("term_parent", "term:1", "term:2"),
        ("term_expression", "term:2", "expression:11"),
        ("term_rule", "term:2", "rule:21"),
        ("domain_rule", "domain:IND-01", "rule:22"),
    } <= edges
    assert all(edge["source"] in ids and edge["target"] in ids for edge in result["edges"])


def test_search_keeps_connected_context_and_excludes_unrelated_records(graph_db):
    _, _, graph = graph_db
    result = graph(q="needle")
    ids = {node["id"] for node in result["nodes"]}
    assert ids == {
        "term:2",
        "term:1",
        "expression:11",
        "rule:21",
        "domain:IND-01",
        "domain:IND-A",
    }
    literal = graph(q="%")
    assert {node["id"] for node in literal["nodes"]} == {"term:4", "domain:IND-02", "domain:IND-A"}
    assert graph(q="no matches")["nodes"] == []


def test_subtree_and_status_filter_with_explicit_focus_preserves_only_parent_context(graph_db):
    _, _, graph = graph_db
    result = graph(focus_id="term:2", domain_cd="IND-01", statuses=["ACTIVE"])
    ids = {node["id"] for node in result["nodes"]}
    assert ids == {"term:2", "term:1", "expression:11", "domain:IND-01", "domain:IND-A"}
    assert result["focus_id"] == "term:2"
    scoped = graph(domain_cd="IND-A", statuses=["INACTIVE"])
    assert "rule:21" in {node["id"] for node in scoped["nodes"]}
    assert "term:3" not in {node["id"] for node in scoped["nodes"]}


def test_limit_includes_context_and_never_returns_dangling_edges(graph_db):
    _, _, graph = graph_db
    result = graph(focus_id="term:2", limit=3)
    assert len(result["nodes"]) == 3
    assert result["truncated"]
    ids = {node["id"] for node in result["nodes"]}
    assert "term:2" in ids
    assert all(edge["source"] in ids and edge["target"] in ids for edge in result["edges"])
    with pytest.raises(NotFound):
        graph(focus_id="term:999")
    with pytest.raises(NotFound):
        graph(focus_id=f"term:{2**64}")


def test_empty_status_results_do_not_fall_back_to_domain_nodes(graph_db):
    _, _, graph = graph_db
    for filters in (
        {"statuses": ["REJECTED"]},
        {"statuses": ["REJECTED"], "domain_cd": "IND-A"},
        {"statuses": ["ACTIVE"], "domain_cd": "IND-03"},
    ):
        result = graph(**filters)
        assert result["nodes"] == []
        assert result["edges"] == []
        assert not result["truncated"]


def test_empty_registry_browses_domains_and_missing_parents_remain_reachable(graph_db):
    conn, namespace, graph = graph_db
    conn.execute(f"DELETE FROM {namespace}.gov_term_expression")
    conn.execute(f"DELETE FROM {namespace}.gov_rule")
    conn.execute(f"DELETE FROM {namespace}.gov_term")
    result = graph()
    assert all(node["kind"] == "domain" for node in result["nodes"])
    assert any(edge["kind"] == "domain_parent" for edge in result["edges"])
    conn.execute(f"DELETE FROM {namespace}.gov_domain WHERE domain_cd='IND-A'")
    result = graph(focus_id="domain:IND-01")
    assert len(result["nodes"]) == 1
    assert not result["truncated"]


def test_disabled_parent_does_not_cut_off_subtree_or_context(graph_db):
    conn, namespace, graph = graph_db
    conn.execute(f"UPDATE {namespace}.gov_domain SET is_enabled = false WHERE domain_cd = 'IND-A'")
    result = graph(domain_cd="IND-A", statuses=["INACTIVE"])
    ids = {node["id"] for node in result["nodes"]}
    assert {"domain:IND-A", "domain:IND-01", "term:2", "rule:21"} <= ids
    assert "term:3" not in ids


def test_candidates_and_their_expressions_are_not_relation_targets(graph_db):
    _, _, graph = graph_db
    candidates = {"term:5", "expression:12", "expression:13", "rule:24"}
    assert candidates.isdisjoint(node["id"] for node in graph()["nodes"])
    assert candidates.isdisjoint(node["id"] for node in graph(focus_id="term:1")["nodes"])
    assert graph(q="Candidate")["nodes"] == []
    assert graph(statuses=["CANDIDATE"])["nodes"] == []
    with pytest.raises(NotFound):
        graph(focus_id="term:5")


@pytest.mark.parametrize(
    "filters",
    [
        {"q": "missing"},
        {"domain_cd": "IND-03"},
        {"statuses": ["CANDIDATE"]},
        {"limit": 1},
        {"focus_id": "term:1"},
    ],
)
def test_domain_options_ignore_graph_filters_and_limit(graph_db, filters):
    _, _, graph = graph_db
    assert graph(**filters)["domain_cds"] == ["IND-01", "IND-02", "IND-A", "TEC-1"]
