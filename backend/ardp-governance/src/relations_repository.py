"""관계 탐색 그래프 조회.

도메인 계층은 코드 규칙으로 계산하고, 용어·표현·규칙 관계는 저장된 참조로 연결.
"""

from __future__ import annotations

from typing import Any

import psycopg

from .domain_options import domain_options
from .domain_scope import DomainHierarchy, load_hierarchy
from .errors import NotFound

#: 노드 CTE. `refs` 는 이 노드가 참조하는 상위 노드 ID 목록이며 관계 유형은 `_edges`
#: 가 구분. `NOT MATERIALIZED` 로 ID·검색 조건을 각 테이블까지 전달.
#: 검토 대기(`CANDIDATE`)는 승인 전 제안이라 제외. 기준 용어가 검토 대기인 변형표현도
#: 연결할 상위 노드가 없어 제외.
_NODES_SQL = """
WITH domain_parents AS (
    SELECT * FROM unnest(%(hierarchy_codes)s::text[], %(hierarchy_parents)s::text[])
        AS h(domain_cd, parent_cd)
), nodes AS NOT MATERIALIZED (
    SELECT 'domain:' || d.domain_cd AS id, 'domain'::text AS kind,
           d.domain_cd AS entity_id, d.domain_nm AS label, d.description,
           d.domain_cd, NULL::text AS status, NULL::text AS origin,
           jsonb_build_object('parent_cd', h.parent_cd) AS metadata,
           array_remove(ARRAY['domain:' || h.parent_cd], NULL) AS refs,
           NULL::bigint AS object_id, h.parent_cd AS ref_domain_cd, NULL::bigint AS ref_term_id
      FROM ardp.gov_domain d
      LEFT JOIN domain_parents h ON h.domain_cd = d.domain_cd
    UNION ALL
    SELECT 'term:' || t.term_id, 'term', t.term_id::text, t.term_nm, t.description,
           t.domain_cd, t.status, t.origin,
           jsonb_build_object('parent_term_id', t.parent_term_id::text),
           array_remove(ARRAY['domain:' || t.domain_cd, 'term:' || t.parent_term_id], NULL),
           t.term_id, t.domain_cd, t.parent_term_id
      FROM ardp.gov_term t
     WHERE t.status <> 'CANDIDATE'
    UNION ALL
    SELECT 'expression:' || e.expression_id, 'expression', e.expression_id::text,
           e.expression, '', t.domain_cd, e.status, e.origin,
           jsonb_build_object('term_id', e.term_id::text, 'expression_type', e.expression_type),
           ARRAY['term:' || e.term_id], e.expression_id, NULL::text, e.term_id
      FROM ardp.gov_term_expression e JOIN ardp.gov_term t ON t.term_id = e.term_id
     WHERE e.status <> 'CANDIDATE' AND t.status <> 'CANDIDATE'
    UNION ALL
    SELECT 'rule:' || r.rule_id, 'rule', r.rule_id::text, r.rule_nm, r.description,
           r.domain_cd, r.status, r.origin,
           jsonb_build_object('term_id', r.term_id::text,
                              'rule_policy', r.rule_policy, 'rule_type', r.rule_type),
           array_remove(ARRAY['domain:' || r.domain_cd, 'term:' || r.term_id], NULL),
           r.rule_id, r.domain_cd, r.term_id
      FROM ardp.gov_rule r
     WHERE r.status <> 'CANDIDATE'
)
"""

_ORDER = "CASE kind WHEN 'term' THEN 0 WHEN 'rule' THEN 1 WHEN 'expression' THEN 2 ELSE 3 END"
#: 응답에서 제거하는 내부 컬럼.
_INTERNAL = {"refs", "object_id", "ref_domain_cd", "ref_term_id"}


def _fetch(
    conn: psycopg.Connection, where: str, args: dict[str, Any], limit: int
) -> list[dict[str, Any]]:
    return conn.execute(
        _NODES_SQL
        + f" SELECT * FROM nodes WHERE {where} ORDER BY {_ORDER}, label, id LIMIT %(cap)s",
        {**args, "cap": limit},
    ).fetchall()


def _filters(
    domain_cd: str, statuses: list[str], hierarchy: DomainHierarchy
) -> tuple[str, dict[str, Any]]:
    clauses = ["true"]
    args: dict[str, Any] = {}
    if domain_cd:
        clauses.append("domain_cd = ANY(%(domain_codes)s)")
        args["domain_codes"] = hierarchy.subtree_codes(domain_cd)
    if statuses:
        # 도메인은 상태가 없어 상태 필터를 통과. 상위 노드는 별도로 읽어 관계 맥락 유지.
        clauses.append("(status IS NULL OR status = ANY(%(statuses)s))")
        args["statuses"] = statuses
    return " AND ".join(clauses), args


def _identities(ids: list[str]) -> tuple[str, dict[str, Any]]:
    """노드 ID 목록의 조회 조건. 합성 ID 대신 원래 PK 로 비교해 인덱스를 쓰기 위함."""
    clauses = []
    args: dict[str, Any] = {}
    for kind in ("domain", "term", "expression", "rule"):
        values = [node_id.split(":", 1)[1] for node_id in ids if node_id.startswith(kind + ":")]
        if not values:
            continue
        key = kind + "_ids"
        column = "domain_cd" if kind == "domain" else "object_id"
        # bigint 범위를 넘는 focus 는 DB 오류 대신 없는 노드로 처리.
        args[key] = values if kind == "domain" else [int(v) for v in values if int(v) < 2**63]
        clauses.append(f"(kind = '{kind}' AND {column} = ANY(%({key})s))")
    return "(" + " OR ".join(clauses) + ")" if clauses else "false", args


def _edges(nodes: list[dict[str, Any]]) -> list[dict[str, str]]:
    included = {node["id"] for node in nodes}
    edges = []
    labels = {
        "domain_parent": "하위 도메인",
        "domain_term": "소속 용어",
        "domain_rule": "소속 규칙",
        "term_parent": "하위 용어",
        "term_expression": "변형표현",
        "term_rule": "적용 규칙",
    }
    for node in nodes:
        for parent in node["refs"]:
            if parent not in included:
                continue
            parent_kind = parent.split(":", 1)[0]
            kind = (
                f"{parent_kind}_parent"
                if parent_kind == node["kind"]
                else f"{parent_kind}_{node['kind']}"
            )
            edges.append(
                {
                    "id": f"{kind}:{parent}>{node['id']}",
                    "source": parent,
                    "target": node["id"],
                    "kind": kind,
                    "label": labels[kind],
                }
            )
    return edges


def relation_graph(
    conn: psycopg.Connection,
    *,
    q: str,
    domain_cd: str,
    statuses: list[str],
    focus_id: str | None,
    limit: int,
) -> dict[str, Any]:
    """검색 결과 또는 지정 노드와 그 이웃, 상위 맥락으로 구성한 그래프.

    기본 조회는 등록 용어·표현·규칙에서 시작하고, 결과가 없을 때만 도메인에서 시작.
    지정한 `focus_id` 는 필터와 무관하게 포함하되 이웃에는 필터 적용. 상위 참조
    노드는 상태·도메인 필터 밖이어도 관계 설명을 위해 포함.

    Raises:
        NotFound: `focus_id` 노드가 없을 때.
    """
    hierarchy = load_hierarchy(conn)
    hierarchy_args = {
        "hierarchy_codes": list(hierarchy.parents),
        "hierarchy_parents": list(hierarchy.parents.values()),
    }

    def fetch(where: str, params: dict[str, Any], cap: int) -> list[dict[str, Any]]:
        return _fetch(conn, where, {**params, **hierarchy_args}, cap)

    filters, args = _filters(domain_cd, statuses, hierarchy)
    cap = limit + 1
    if focus_id:
        where, focus_args = _identities([focus_id])
        seeds = fetch(where, focus_args, 1)
        if not seeds:
            raise NotFound(f"관계 탐색 객체 {focus_id} 이 없다")
    elif q:
        # `%` · `_` 를 와일드카드가 아닌 입력 글자 그대로 검색.
        literal = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        seeds = fetch(
            filters
            + " AND (label ILIKE %(q)s OR description ILIKE %(q)s OR entity_id ILIKE %(q)s)",
            {**args, "q": f"%{literal}%"},
            cap,
        )
    else:
        seeds = fetch(filters + " AND kind <> 'domain'", args, cap)
        if not seeds and not statuses:
            # 데이터가 없는 도메인을 골라도 빈 화면 대신 그 도메인(미지정 시 최상위)에서
            # 시작. 상태 필터가 있으면 미대체. 빈 결과를 도메인으로 채우면 해당 상태의
            # 대상이 있는 것처럼 보이기 때문.
            seed_where = "domain_cd = %(domain_id)s" if domain_cd else "ref_domain_cd IS NULL"
            seeds = fetch(
                "kind = 'domain' AND " + seed_where,
                {"domain_id": domain_cd},
                cap,
            )

    # 표시 공간 배분: 소수의 시작 노드(`limit // 8`) → 이웃 → 나머지 검색 결과.
    # 수천 개의 도메인이나 검색 결과로 화면을 채우지 않기 위함.
    anchors = seeds[: max(1, limit // 8)]
    anchor_ids = [row["id"] for row in anchors]
    references = list({ref for row in anchors for ref in row["refs"]})
    reference_where, reference_args = _identities(references)
    neighbors = (
        fetch(
            filters + " AND NOT (id = ANY(%(anchors)s))"
            " AND (ref_domain_cd = ANY(%(anchor_domains)s::text[])"
            " OR ref_term_id = ANY(%(anchor_terms)s::bigint[])"
            f" OR {reference_where})",
            {
                **args,
                **reference_args,
                "anchors": anchor_ids,
                "anchor_domains": [row["domain_cd"] for row in anchors if row["kind"] == "domain"],
                "anchor_terms": [row["object_id"] for row in anchors if row["kind"] == "term"],
            },
            cap,
        )
        if anchors
        else []
    )
    candidates = anchors + neighbors + seeds[len(anchors) :]
    known = {row["id"]: row for row in candidates}
    # 상위 맥락 확장. 방문한 ID 는 다시 읽지 않아 순환 참조에도 종료하고,
    # `context_cap` 으로 메모리 사용도 제한.
    context_cap = 4 * cap
    visited = set(known)
    frontier = {ref for row in candidates for ref in row["refs"]} - visited
    context_truncated = False
    while frontier:
        remaining = context_cap - len(known)
        if remaining <= 0:
            context_truncated = True
            break
        context_where, context_args = _identities(sorted(frontier))
        batch = fetch(context_where, context_args, remaining + 1)
        visited.update(frontier)
        if len(batch) > remaining:
            context_truncated = True
            batch = batch[:remaining]
        known.update((row["id"], row) for row in batch)
        frontier = {ref for row in batch for ref in row["refs"]} - visited

    selected: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        pending = [candidate["id"]]
        while pending and len(selected) < limit:
            node_id = pending.pop()
            if node_id in selected or node_id not in known:
                continue
            node = known[node_id]
            selected[node_id] = node
            pending.extend(reversed(node["refs"]))

    rows = list(selected.values())
    return {
        "nodes": [
            {key: value for key, value in row.items() if key not in _INTERNAL} for row in rows
        ],
        "edges": _edges(rows),
        "truncated": context_truncated or len(known) > len(rows),
        "limit": limit,
        "focus_id": focus_id,
        "domain_cds": domain_options(conn, "relations", hierarchy),
    }
