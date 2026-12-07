"""용어·표현의 SQL. 판단은 `service.py` 가 하고 여기서는 질의만 수행."""

from __future__ import annotations

from typing import Any

import psycopg

from .domain_scope import build_hierarchy, subtree_codes

#: 정렬 허용 컬럼의 화이트리스트. 정렬 키는 SQL 조각이라 파라미터 바인딩이 불가하고,
#: 입력 문자열을 그대로 이으면 주입 경로가 되기 때문.
SORTABLE = {
    "term_nm": "t.term_nm",
    "domain_cd": "t.domain_cd",
    "updated_at": "t.updated_at",
    "status": "t.status",
}

#: 목록·상세 공통 선택 컬럼. 표현 수는 저장하지 않고 집계(001 규칙 ②).
#: 후보 표현은 후보 검토 대상이라 표현 수에서 제외.
_TERM_COLUMNS = """
    t.term_id, t.domain_cd, t.term_nm, t.description,
    t.status, t.origin, t.updated_at, t.updated_by,
    (SELECT count(*) FROM ardp.gov_term_expression e
      WHERE e.term_id = t.term_id AND e.status <> 'CANDIDATE') AS expression_count
"""


def list_terms(
    conn: psycopg.Connection,
    *,
    q: str,
    domain_cd: str,
    statuses: list[str],
    sort: str,
    desc: bool,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    """용어 목록 한 페이지와 전체 건수.

    `q` 는 용어명·설명과 변형표현까지 검색. 문서에 적힌 표기로 표준용어를 찾는 것이
    주 용도이기 때문. `sort` 는 호출부가 검증한 `SORTABLE` 의 키. `statuses` 가 빈
    목록이면 상태 필터 미적용. `domain_cd` 는 하위 도메인까지 포함.

    Returns:
        행 목록과 필터 적용 후 전체 건수.
    """
    where = ["TRUE"]
    args: dict[str, Any] = {}

    if q:
        where.append("""(
            t.term_nm ILIKE %(q)s
            OR t.description ILIKE %(q)s
            OR EXISTS (SELECT 1 FROM ardp.gov_term_expression e
                        WHERE e.term_id = t.term_id AND e.expression ILIKE %(q)s)
        )""")
        args["q"] = f"%{q}%"
    if domain_cd:
        where.append("t.domain_cd = ANY(%(domain_codes)s)")
        args["domain_codes"] = subtree_codes(conn, domain_cd)
    if statuses:
        where.append("t.status = ANY(%(statuses)s)")
        args["statuses"] = statuses

    clause = " AND ".join(where)
    total = conn.execute(
        f"SELECT count(*) AS n FROM ardp.gov_term t WHERE {clause}", args
    ).fetchone()["n"]

    order = SORTABLE.get(sort, SORTABLE["updated_at"])
    # 마지막 정렬 키 `term_id`: 동순위 행의 순서가 페이지마다 달라지면 일부 행이
    # 중복 노출되거나 누락되기 때문.
    direction = "DESC" if desc else "ASC"
    rows = conn.execute(
        f"SELECT {_TERM_COLUMNS} FROM ardp.gov_term t"
        f" WHERE {clause} ORDER BY {order} {direction}, t.term_id"
        " LIMIT %(limit)s OFFSET %(offset)s",
        {**args, "limit": limit, "offset": offset},
    ).fetchall()

    if q and rows:
        _attach_matches(conn, rows, q)
    return rows, total


def _attach_matches(conn: psycopg.Connection, rows: list[dict[str, Any]], q: str) -> None:
    """검색어에 매칭된 표현을 각 행의 `matched_expressions` 에 추가.

    한 번의 질의로 조회. 행마다 조회하면 페이지 크기만큼 왕복이 발생하기 때문.
    """
    hits = conn.execute(
        "SELECT term_id, expression FROM ardp.gov_term_expression"
        " WHERE term_id = ANY(%(ids)s) AND expression ILIKE %(q)s"
        " ORDER BY expression_id",
        {"ids": [r["term_id"] for r in rows], "q": f"%{q}%"},
    ).fetchall()
    by_term: dict[int, list[str]] = {}
    for hit in hits:
        by_term.setdefault(hit["term_id"], []).append(hit["expression"])
    for row in rows:
        row["matched_expressions"] = by_term.get(row["term_id"], [])


def get_term(conn: psycopg.Connection, term_id: int) -> dict[str, Any] | None:
    return conn.execute(
        f"SELECT {_TERM_COLUMNS}, t.review_comment, t.reviewed_by, t.reviewed_at"
        " FROM ardp.gov_term t WHERE t.term_id = %s",
        (term_id,),
    ).fetchone()


def expressions_of(conn: psycopg.Connection, term_id: int) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT expression_id, term_id, expression, expression_type, status, origin"
        "  FROM ardp.gov_term_expression WHERE term_id = %s ORDER BY expression_id",
        (term_id,),
    ).fetchall()


def find_term_by_name(conn: psycopg.Connection, domain_cd: str, term_nm: str) -> int | None:
    row = conn.execute(
        "SELECT term_id FROM ardp.gov_term WHERE domain_cd = %s AND term_nm = %s",
        (domain_cd, term_nm),
    ).fetchone()
    return row["term_id"] if row else None


def insert_term(
    conn: psycopg.Connection, *, domain_cd: str, term_nm: str, description: str
) -> dict[str, Any]:
    """표준용어 한 건 등록.

    `status` · `origin` 은 요청에서 받지 않고 `ACTIVE` · `LEGACY` 로 고정. 화면 등록은
    레거시 조직 담당자가 넣는 활성 용어이기 때문(004). `EXPERT` 는 `source_ref` 가
    필수라 별도 경로 필요. `AGENT` 는 `insert_candidate_term` 담당.

    Returns:
        `term_id` 를 담은 행.
    """
    return conn.execute(
        "INSERT INTO ardp.gov_term (domain_cd, term_nm, description, status, origin)"
        " VALUES (%s, %s, %s, 'ACTIVE', 'LEGACY') RETURNING term_id",
        (domain_cd, term_nm, description),
    ).fetchone()


def insert_candidate_term(
    conn: psycopg.Connection, *, domain_cd: str, term_nm: str, description: str, run_id: str
) -> dict[str, Any]:
    """Domain Agent 가 제안한 후보 용어 한 건 등록.

    `status` · `origin` 은 `CANDIDATE` · `AGENT` 로 고정. 기계가 문서에서 추론한
    제안이기 때문(004). `source_ref` 에는 그 추론을 낸 `run_id` 저장(004 §3).

    Returns:
        `term_id` 를 담은 행.
    """
    return conn.execute(
        "INSERT INTO ardp.gov_term"
        "       (domain_cd, term_nm, description, status, origin, source_ref)"
        " VALUES (%s, %s, %s, 'CANDIDATE', 'AGENT', %s) RETURNING term_id",
        (domain_cd, term_nm, description, run_id),
    ).fetchone()


def insert_candidate_expression(
    conn: psycopg.Connection, *, term_id: int, expression: str, expression_type: str, run_id: str
) -> dict[str, Any]:
    """Domain Agent 가 제안한 후보 표현 한 건 등록. `status` · `origin` 고정은 후보 용어와 같음.

    Returns:
        `expression_id` 를 담은 행.
    """
    return conn.execute(
        "INSERT INTO ardp.gov_term_expression"
        "       (term_id, expression, expression_type, status, origin, source_ref)"
        " VALUES (%s, %s, %s, 'CANDIDATE', 'AGENT', %s) RETURNING expression_id",
        (term_id, expression, expression_type, run_id),
    ).fetchone()


def insert_evidence(
    conn: psycopg.Connection,
    *,
    term_id: int | None = None,
    expression_id: int | None = None,
    rule_id: int | None = None,
    run_id: str,
    ref_type: str,
    ref_id: str,
    ref_reason: str | None,
    ref_confidence: float | None,
) -> None:
    """제안의 근거 한 건 등록.

    `term_id` · `expression_id` · `rule_id` 중 정확히 하나만 지정. 표의
    `gov_evidence_points_at_exactly_one` CHECK 가 요구하기 때문. 이유가 대상이 아니라
    근거에 붙으므로 제안 하나에 근거가 여럿일 수 있음(008).
    """
    conn.execute(
        "INSERT INTO ardp.gov_evidence"
        "       (term_id, expression_id, rule_id, run_id,"
        "        ref_type, ref_id, ref_reason, ref_confidence)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        (term_id, expression_id, rule_id, run_id, ref_type, ref_id, ref_reason, ref_confidence),
    )


def set_actor(conn: psycopg.Connection, actor: str) -> None:
    """이 트랜잭션의 변경 이력 행위자. `db.writing` 을 쓰지 않는 일괄 경로용."""
    conn.execute("SELECT set_config('ardp.actor', %s, true)", (actor,))


def check_deferred_constraints(conn: psycopg.Connection) -> None:
    """지연 제약 즉시 확인. 커밋 전에 근거 필수 트리거(008) 위반을 보기 위함."""
    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")


def set_term_parent(conn: psycopg.Connection, term_id: int, parent_term_id: int) -> None:
    """용어의 상위 용어 지정(006). 자기 자신 지정은 표의 CHECK 가 차단."""
    conn.execute(
        "UPDATE ardp.gov_term SET parent_term_id = %s WHERE term_id = %s",
        (parent_term_id, term_id),
    )


def update_term(conn: psycopg.Connection, term_id: int, changes: dict[str, Any]) -> None:
    """전달된 컬럼만 수정. `updated_at` · `updated_by` 는 트리거가 기록.

    `changes` 의 키는 SQL 에 직접 삽입되므로 요청 스키마로 검증된 필드명만 전달.
    """
    sets = ", ".join(f"{col} = %({col})s" for col in changes)
    conn.execute(
        f"UPDATE ardp.gov_term SET {sets} WHERE term_id = %(term_id)s",
        {**changes, "term_id": term_id},
    )


def set_term_status(
    conn: psycopg.Connection, term_id: int, status: str, comment: str | None
) -> None:
    """상태 전환과 검토 흔적(의견 · 검토자 · 시각) 기록.

    상태값만으로는 판단 시점과 주체가 남지 않기 때문.
    """
    conn.execute(
        "UPDATE ardp.gov_term"
        "   SET status = %s, review_comment = %s,"
        "       reviewed_by = ardp.actor(), reviewed_at = now()"
        " WHERE term_id = %s",
        (status, comment, term_id),
    )


def get_expression(conn: psycopg.Connection, expression_id: int) -> dict[str, Any] | None:
    return conn.execute(
        "SELECT expression_id, term_id, expression, expression_type, status, origin"
        "  FROM ardp.gov_term_expression WHERE expression_id = %s",
        (expression_id,),
    ).fetchone()


def find_expression(conn: psycopg.Connection, term_id: int, expression: str) -> int | None:
    row = conn.execute(
        "SELECT expression_id FROM ardp.gov_term_expression WHERE term_id = %s AND expression = %s",
        (term_id, expression),
    ).fetchone()
    return row["expression_id"] if row else None


def insert_expression(
    conn: psycopg.Connection,
    *,
    term_id: int,
    expression: str,
    expression_type: str,
    status: str = "ACTIVE",
) -> dict[str, Any]:
    return conn.execute(
        "INSERT INTO ardp.gov_term_expression"
        "       (term_id, expression, expression_type, status, origin)"
        " VALUES (%s, %s, %s, %s, 'LEGACY') RETURNING expression_id",
        (term_id, expression, expression_type, status),
    ).fetchone()


def update_expression(
    conn: psycopg.Connection, expression_id: int, changes: dict[str, Any]
) -> None:
    """전달된 컬럼만 수정. `changes` 의 키는 SQL 에 직접 삽입되므로 검증된 필드명만 전달."""
    sets = ", ".join(f"{col} = %({col})s" for col in changes)
    conn.execute(
        f"UPDATE ardp.gov_term_expression SET {sets} WHERE expression_id = %(expression_id)s",
        {**changes, "expression_id": expression_id},
    )


def set_expression_status(
    conn: psycopg.Connection, expression_id: int, status: str, comment: str | None
) -> None:
    conn.execute(
        "UPDATE ardp.gov_term_expression"
        "   SET status = %s, review_comment = %s,"
        "       reviewed_by = ardp.actor(), reviewed_at = now()"
        " WHERE expression_id = %s",
        (status, comment, expression_id),
    )


def delete_term(conn: psycopg.Connection, term_id: int) -> bool:
    """`ACTIVE` 가 아닌 용어 한 건 삭제.

    `status <> 'ACTIVE'` 조건을 DELETE 문에 둠. 조회 후 판정하고 지우면 그 사이
    활성화된 용어가 삭제될 수 있기 때문. 소속 표현은 FK CASCADE 로 함께 삭제.

    Returns:
        삭제 시 True. 용어가 없거나 `ACTIVE` 면 False.
    """
    return (
        conn.execute(
            "DELETE FROM ardp.gov_term WHERE term_id = %s AND status <> 'ACTIVE' RETURNING term_id",
            (term_id,),
        ).fetchone()
        is not None
    )


def delete_expression(conn: psycopg.Connection, expression_id: int) -> bool:
    return (
        conn.execute(
            "DELETE FROM ardp.gov_term_expression WHERE expression_id = %s RETURNING expression_id",
            (expression_id,),
        ).fetchone()
        is not None
    )


def origins(conn: psycopg.Connection) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT origin AS code, description FROM ardp.gov_origin ORDER BY origin"
    ).fetchall()


def domains(conn: psycopg.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT domain_cd AS code, domain_nm AS name, description,"
        " is_enabled FROM ardp.gov_domain ORDER BY domain_cd"
    ).fetchall()
    hierarchy = build_hierarchy(row["code"] for row in rows)
    return [
        {
            "code": row["code"],
            "name": row["name"],
            "description": row["description"],
            "parent_cd": hierarchy.parents[row["code"]],
        }
        for row in rows
        if row["is_enabled"]
    ]


def expression_types(conn: psycopg.Connection) -> list[dict[str, Any]]:
    return conn.execute(
        "SELECT expression_type AS code, description"
        "  FROM ardp.gov_expression_type ORDER BY expression_type"
    ).fetchall()


def code_exists(conn: psycopg.Connection, table: str, column: str, value: str) -> bool:
    """코드표에 값이 있는지 확인.

    `table` · `column` 은 SQL 에 직접 삽입되므로 고정 문자열만 전달. 사용자 입력을
    넘기면 주입 경로가 되기 때문.
    """
    return (
        conn.execute(f"SELECT 1 FROM ardp.{table} WHERE {column} = %s", (value,)).fetchone()
        is not None
    )


def term_history(
    conn: psycopg.Connection,
    term_id: int,
    *,
    limit: int,
    offset: int,
    expression_id: int | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """용어와 소속 표현의 변경 이력. 삭제된 표현은 로그의 `before.term_id` 로 연결."""
    clause = """(
        (table_nm = 'gov_term' AND row_pk = %(term_id)s AND %(expression_id)s IS NULL)
        OR (table_nm = 'gov_term_expression'
            AND (before ->> 'term_id' = %(term_id)s OR after ->> 'term_id' = %(term_id)s)
            AND (%(expression_id)s IS NULL OR row_pk = %(expression_id)s))
    )"""
    args = {
        "term_id": str(term_id),
        "expression_id": str(expression_id) if expression_id is not None else None,
    }
    # NULL 파라미터의 타입을 PostgreSQL 이 추론할 수 있도록 `::text` 명시.
    clause = clause.replace("%(expression_id)s", "%(expression_id)s::text")
    total = conn.execute(
        f"SELECT count(*) AS n FROM ardp.gov_change_log WHERE {clause}", args
    ).fetchone()["n"]
    rows = conn.execute(
        "SELECT change_id, table_nm, row_pk, action, changed_columns, "
        "before, after, changed_by, changed_at FROM ardp.gov_change_log "
        f"WHERE {clause} ORDER BY changed_at DESC, change_id DESC "
        "LIMIT %(limit)s OFFSET %(offset)s",
        {**args, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total
