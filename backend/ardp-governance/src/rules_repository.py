"""규칙의 SQL. 판단은 `rules_service.py` 가 하고 여기서는 질의만 수행."""

from __future__ import annotations

from typing import Any

import psycopg

from .domain_scope import descendant_pattern

#: 목록의 정렬. 화면이 정렬 축을 고르지 않으므로 고정한다. 요청이 정렬 키를 주면
#: 그 문자열이 SQL 조각으로 들어가 주입 경로가 되고, 화이트리스트로 막더라도 쓰지
#: 않는 파라미터를 계약에 남기게 된다.
#:
#: `rule_id` 가 마지막 키인 이유는 `updated_at` 동순위 행의 순서가 페이지마다
#: 달라지면 일부 행이 중복 노출되거나 누락되기 때문.
_ORDER_BY = " ORDER BY r.updated_at DESC, r.rule_id DESC"

#: 목록·상세 공통 선택 목록. 대상 용어의 이름과 상태를 조인해 행마다 추가 조회가
#: 발생하지 않도록 한다.
_RULE_COLUMNS = """
    r.rule_id, r.domain_cd, r.rule_nm, r.description,
    r.rule_policy, r.rule_type, r.pattern,
    r.term_id, t.term_nm, t.status AS term_status,
    r.status, r.origin, r.source_ref,
    r.review_comment, r.reviewed_by, r.reviewed_at,
    r.updated_at, r.updated_by
"""

_FROM_RULE = " FROM ardp.gov_rule r JOIN ardp.gov_term t ON t.term_id = r.term_id"


def list_rules(
    conn: psycopg.Connection,
    *,
    q: str,
    domain_cd: str,
    rule_policy: str,
    rule_type: str,
    statuses: list[str],
    term_id: int | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    """목록 한 페이지와 전체 건수를 조회한다.

    `q` 는 규칙명·설명과 대상 용어명을 함께 본다. 어느 용어의 기준인지로 찾는 것이
    이 검색의 주된 쓰임이기 때문. `statuses` 는 빈 목록이면 상태를 거르지 않는다.
    정렬은 `_ORDER_BY` 로 고정이다.

    Returns:
        행 목록과 필터 적용 후 전체 건수.
    """
    where = ["TRUE"]
    args: dict[str, Any] = {}

    if q:
        where.append("""(
            r.rule_nm ILIKE %(q)s
            OR r.description ILIKE %(q)s
            OR t.term_nm ILIKE %(q)s
        )""")
        args["q"] = f"%{q}%"
    if domain_cd:
        pattern = descendant_pattern(domain_cd)
        if pattern:
            where.append("(r.domain_cd = %(domain_cd)s OR r.domain_cd ~ %(domain_pattern)s)")
            args["domain_pattern"] = pattern
        else:
            where.append("r.domain_cd = %(domain_cd)s")
        args["domain_cd"] = domain_cd
    if rule_policy:
        where.append("r.rule_policy = %(rule_policy)s")
        args["rule_policy"] = rule_policy
    if rule_type:
        where.append("r.rule_type = %(rule_type)s")
        args["rule_type"] = rule_type
    if statuses:
        where.append("r.status = ANY(%(statuses)s)")
        args["statuses"] = statuses
    if term_id is not None:
        where.append("r.term_id = %(term_id)s")
        args["term_id"] = term_id

    clause = " AND ".join(where)
    total = conn.execute(f"SELECT count(*) AS n{_FROM_RULE} WHERE {clause}", args).fetchone()["n"]

    rows = conn.execute(
        f"SELECT {_RULE_COLUMNS}{_FROM_RULE}"
        f" WHERE {clause}{_ORDER_BY}"
        " LIMIT %(limit)s OFFSET %(offset)s",
        {**args, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def get_rule(conn: psycopg.Connection, rule_id: int) -> dict[str, Any] | None:
    return conn.execute(
        f"SELECT {_RULE_COLUMNS}{_FROM_RULE} WHERE r.rule_id = %s",
        (rule_id,),
    ).fetchone()


def find_rule_by_name(conn: psycopg.Connection, domain_cd: str, rule_nm: str) -> int | None:
    """같은 도메인에서 그 이름의 규칙 번호. `rule_name_in_domain_idx` 와 같은 기준."""
    row = conn.execute(
        "SELECT rule_id FROM ardp.gov_rule WHERE domain_cd = %s AND rule_nm = %s",
        (domain_cd, rule_nm),
    ).fetchone()
    return row["rule_id"] if row else None


def insert_candidate_rule(
    conn: psycopg.Connection,
    *,
    domain_cd: str,
    rule_nm: str,
    rule_policy: str,
    rule_type: str,
    term_id: int,
    pattern: str | None,
    description: str,
    run_id: str,
) -> dict[str, Any]:
    """Domain Agent 가 제안한 후보 규칙 한 줄을 등록한다.

    `status` · `origin` 은 후보 용어와 같은 이유로 여기서 고정 (`CANDIDATE` ·
    `AGENT`). 근거가 같은 트랜잭션에 없으면 `gov_rule_agent_evidence` 트리거가
    커밋을 막음 (008).

    Returns:
        `rule_id` 를 담은 행.
    """
    return conn.execute(
        "INSERT INTO ardp.gov_rule"
        "       (domain_cd, rule_nm, rule_policy, rule_type, term_id, pattern,"
        "        description, status, origin, source_ref)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, 'CANDIDATE', 'AGENT', %s) RETURNING rule_id",
        (domain_cd, rule_nm, rule_policy, rule_type, term_id, pattern, description, run_id),
    ).fetchone()


def set_rule_status(
    conn: psycopg.Connection, rule_id: int, status: str, comment: str | None
) -> None:
    """상태를 전환하고 검토 흔적을 함께 기록한다.

    상태값만으로는 판단 시점과 주체가 남지 않기 때문. `updated_at` 과 `updated_by`
    는 트리거가 기록한다.
    """
    conn.execute(
        "UPDATE ardp.gov_rule"
        "   SET status = %s, review_comment = %s,"
        "       reviewed_by = ardp.actor(), reviewed_at = now()"
        " WHERE rule_id = %s",
        (status, comment, rule_id),
    )


def delete_rule(conn: psycopg.Connection, rule_id: int) -> bool:
    """`ACTIVE` 가 아닌 규칙 한 줄을 지운다.

    `status <> 'ACTIVE'` 를 DELETE 문 자체에 둔다. 조회 후 판정하고 지우면 그
    사이에 활성화된 규칙이 지워질 수 있기 때문. 연결된 근거는 FK 의 CASCADE 로
    함께 사라진다.

    Returns:
        지웠으면 True. 규칙이 없거나 `ACTIVE` 면 False.
    """
    return (
        conn.execute(
            "DELETE FROM ardp.gov_rule WHERE rule_id = %s AND status <> 'ACTIVE' RETURNING rule_id",
            (rule_id,),
        ).fetchone()
        is not None
    )


def rule_exists(conn: psycopg.Connection, rule_id: int) -> bool:
    return (
        conn.execute("SELECT 1 FROM ardp.gov_rule WHERE rule_id = %s", (rule_id,)).fetchone()
        is not None
    )


def evidences_of(
    conn: psycopg.Connection, rule_id: int, *, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    """규칙에 붙은 발견 근거를 조회한다.

    Returns:
        행 목록과 전체 건수.
    """
    total = conn.execute(
        "SELECT count(*) AS n FROM ardp.gov_evidence WHERE rule_id = %s", (rule_id,)
    ).fetchone()["n"]
    rows = conn.execute(
        "SELECT evidence_id, rule_id, run_id, ref_type, ref_id, ref_reason, ref_confidence,"
        "       updated_at, updated_by"
        "  FROM ardp.gov_evidence WHERE rule_id = %(rule_id)s"
        " ORDER BY evidence_id LIMIT %(limit)s OFFSET %(offset)s",
        {"rule_id": rule_id, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def rule_history(
    conn: psycopg.Connection, rule_id: int, *, limit: int, offset: int
) -> tuple[list[dict[str, Any]], int]:
    """규칙 마스터의 변경 이력을 조회한다.

    근거의 이력은 합치지 않는다. 규칙이 어떻게 검토됐는지를 묻는 화면이고, 근거는
    제안 시점에 함께 들어와 이후 바뀌지 않기 때문.

    Returns:
        행 목록과 전체 건수.
    """
    clause = "table_nm = 'gov_rule' AND row_pk = %(rule_id)s"
    args = {"rule_id": str(rule_id)}
    total = conn.execute(
        f"SELECT count(*) AS n FROM ardp.gov_change_log WHERE {clause}", args
    ).fetchone()["n"]
    rows = conn.execute(
        "SELECT change_id, table_nm, row_pk, action, changed_columns,"
        "       before, after, changed_by, changed_at FROM ardp.gov_change_log"
        f" WHERE {clause} ORDER BY changed_at DESC, change_id DESC"
        " LIMIT %(limit)s OFFSET %(offset)s",
        {**args, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def rule_policies(conn: psycopg.Connection) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT rule_policy AS code, description FROM ardp.gov_rule_policy ORDER BY rule_policy"
    ).fetchall()


def rule_types(conn: psycopg.Connection) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT rule_type AS code, description FROM ardp.gov_rule_type ORDER BY rule_type"
    ).fetchall()
