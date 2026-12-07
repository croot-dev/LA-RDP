"""`candidate` 뷰 기반 후보(용어·표현·규칙) 검토 목록과 발견 근거 조회."""

from __future__ import annotations

from typing import Any

import psycopg

from . import repository, rules_repository
from .domain_scope import load_hierarchy
from .errors import NotFound

_FROM = " FROM ardp.candidate c LEFT JOIN ardp.gov_term t ON t.term_id = c.target_term_id"
#: 근거 `ref_id`(S3 URI)에서 Job ID 를 뽑는 식. 계약상 경로 `s3://{bucket}/job/{job_id}/`
#: 만 사용. `run_id` 는 묶음의 `batch_id` 일 수 있어 Job 을 알 수 없기 때문.
_JOB_ID = "substring(ev.ref_id FROM '^s3://[^/?#]+/job/([1-9][0-9]*)/')"
_EVIDENCE_TARGET = """(
    (c.candidate_type = 'TERM' AND ev.term_id = c.subject_id)
    OR (c.candidate_type = 'EXPRESSION' AND ev.expression_id = c.subject_id)
    OR (c.candidate_type = 'RULE' AND ev.rule_id = c.subject_id)
)"""
_COLUMNS = f"""c.*, t.term_nm AS target_term_nm, t.status AS target_term_status,
    (SELECT min(log.changed_at) FROM ardp.gov_change_log log
     WHERE log.table_nm = CASE c.candidate_type
         WHEN 'TERM' THEN 'gov_term'
         WHEN 'EXPRESSION' THEN 'gov_term_expression'
         WHEN 'RULE' THEN 'gov_rule' END
       AND log.row_pk = c.subject_id::text AND log.action = 'INSERT') AS proposed_at,
    ARRAY(SELECT DISTINCT {_JOB_ID} FROM ardp.gov_evidence ev
          WHERE {_EVIDENCE_TARGET} AND {_JOB_ID} IS NOT NULL ORDER BY 1) AS job_ids
"""
_EVIDENCE_KEYS = {"TERM": "term_id", "EXPRESSION": "expression_id", "RULE": "rule_id"}
#: 전체 AGENT 후보의 Job 선택지 질의. 유형별 동등 조인을 UNION 해 근거 × 후보 OR 조인의
#: 중첩 루프를 회피.
_JOB_OPTIONS_SQL = (
    "SELECT DISTINCT job_id FROM ("
    + " UNION ALL ".join(
        f"SELECT {_JOB_ID} AS job_id FROM ardp.gov_evidence ev"
        f" JOIN ardp.candidate c ON c.subject_id = ev.{key}"
        f" AND c.candidate_type = '{kind}' WHERE c.origin = 'AGENT'"
        for kind, key in _EVIDENCE_KEYS.items()
    )
    + ") jobs WHERE job_id IS NOT NULL"
)


def list_candidates(
    conn: psycopg.Connection,
    *,
    status: str,
    candidate_type: str | None,
    domain_cd: str,
    q: str,
    page: int,
    size: int,
    job_id: int | None = None,
) -> dict[str, Any]:
    """AGENT 후보 목록 한 페이지.

    상태별 건수(`counts`)는 상태 필터만 빼고 집계. Job·도메인 선택지는 모든 필터와
    페이지를 무시하고 집계.
    """
    where = ["c.origin = 'AGENT'"]
    args: dict[str, Any] = {}
    hierarchy = load_hierarchy(conn)
    if candidate_type:
        where.append("c.candidate_type = %(kind)s")
        args["kind"] = candidate_type
    if domain_cd:
        where.append("c.domain_cd = ANY(%(domains)s)")
        args["domains"] = hierarchy.subtree_codes(domain_cd)
    if job_id is not None:
        where.append(
            f"EXISTS (SELECT 1 FROM ardp.gov_evidence ev WHERE {_EVIDENCE_TARGET}"
            f" AND {_JOB_ID} = %(job_id)s)"
        )
        args["job_id"] = str(job_id)
    if q.strip():
        where.append(
            "(c.discovered_text ILIKE %(q)s OR c.proposal_detail ILIKE %(q)s"
            " OR t.term_nm ILIKE %(q)s)"
        )
        args["q"] = f"%{q.strip()}%"
    clause = " AND ".join(where)
    counts = dict.fromkeys(("CANDIDATE", "ACTIVE", "REJECTED", "INACTIVE"), 0)
    for row in conn.execute(
        f"SELECT c.status, count(*) AS n{_FROM} WHERE {clause} GROUP BY c.status", args
    ).fetchall():
        counts[row["status"]] = row["n"]
    rows = conn.execute(
        f"SELECT {_COLUMNS}{_FROM} WHERE {clause} AND c.status = %(status)s"
        " ORDER BY CASE c.candidate_type WHEN 'TERM' THEN 0 WHEN 'EXPRESSION' THEN 1 ELSE 2 END,"
        " proposed_at DESC NULLS LAST, c.subject_id DESC"
        " LIMIT %(size)s OFFSET %(offset)s",
        {**args, "status": status, "size": size, "offset": (page - 1) * size},
    ).fetchall()
    # 선택지를 현재 필터로 좁히면 다른 Job 으로 전환 불가.
    job_ids = [row["job_id"] for row in conn.execute(_JOB_OPTIONS_SQL).fetchall()]
    # 후보가 하위 코드에만 있어도 상위 도메인을 선택지에 포함.
    domain_cds = hierarchy.with_ancestors(
        row["domain_cd"]
        for row in conn.execute(
            "SELECT DISTINCT domain_cd FROM ardp.candidate"
            " WHERE origin = 'AGENT' ORDER BY domain_cd"
        ).fetchall()
    )
    return {
        "items": rows,
        "total": counts[status],
        "counts": counts,
        "job_ids": sorted(job_ids, key=int, reverse=True),
        "domain_cds": domain_cds,
        "page": page,
        "size": size,
        "total_pages": max(1, (counts[status] + size - 1) // size),
    }


def get_candidate(
    conn: psycopg.Connection, candidate_type: str, subject_id: int, *, evidence_page: int = 1
) -> dict[str, Any]:
    """후보 상세와 발견 근거 한 쪽(5건).

    Raises:
        NotFound: 후보가 없거나 원본 행이 없을 때.
    """
    row = conn.execute(
        f"SELECT {_COLUMNS}{_FROM}"
        " WHERE c.candidate_type = %s AND c.subject_id = %s AND c.origin = 'AGENT'",
        (candidate_type, subject_id),
    ).fetchone()
    if row is None:
        raise NotFound(f"후보 {candidate_type}/{subject_id} 이 없다")
    if candidate_type == "TERM":
        record = repository.get_term(conn, subject_id)
    elif candidate_type == "EXPRESSION":
        record = repository.get_expression(conn, subject_id)
    else:
        record = rules_repository.get_rule(conn, subject_id)
    if record is None:
        raise NotFound(f"후보 {candidate_type}/{subject_id} 이 없다")
    row.update(
        {
            key: record.get(key)
            for key in ("description", "expression_type", "rule_policy", "rule_type", "pattern")
        }
    )
    # 컬럼 식별자는 고정 매핑에서만 가져옴. 요청 값을 SQL 에 잇지 않기 위함.
    key = _EVIDENCE_KEYS[candidate_type]
    row["evidences"] = conn.execute(
        "SELECT evidence_id, run_id, ref_type, ref_id, ref_reason, ref_confidence,"
        f" {_JOB_ID} AS job_id FROM ardp.gov_evidence ev WHERE {key} = %(id)s"
        " ORDER BY evidence_id LIMIT 5 OFFSET %(offset)s",
        {"id": subject_id, "offset": (evidence_page - 1) * 5},
    ).fetchall()
    row["evidence_page"] = evidence_page
    return row
