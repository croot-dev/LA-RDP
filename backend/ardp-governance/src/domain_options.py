"""목록 화면의 도메인 선택지. 화면 필터와 무관하게 실제 데이터 기준."""

from typing import Literal

import psycopg

from .domain_scope import DomainHierarchy, load_hierarchy

_SQL = """
SELECT d.domain_cd FROM ardp.gov_domain d
WHERE (%(terms)s AND EXISTS (
    SELECT 1 FROM ardp.gov_term t
    WHERE t.domain_cd = d.domain_cd AND t.status <> 'CANDIDATE'
)) OR (%(rules)s AND EXISTS (
    SELECT 1 FROM ardp.gov_rule r
    WHERE r.domain_cd = d.domain_cd AND r.status <> 'CANDIDATE'
))
"""


def domain_options(
    conn: psycopg.Connection,
    scope: Literal["terms", "rules", "relations"],
    hierarchy: DomainHierarchy | None = None,
) -> list[str]:
    """후보 제외 데이터가 있는 도메인과 등록된 상위 도메인.

    도메인 인덱스로 존재 여부만 확인. 목록의 검색·상태·페이지와 그래프 한도는 선택지에
    미적용. 표현은 소속 용어와 같은 도메인이라 별도 조회 불필요. `hierarchy` 미지정 시
    DB 에서 계층을 다시 읽음.
    """
    rows = conn.execute(
        _SQL, {"terms": scope in ("terms", "relations"), "rules": scope in ("rules", "relations")}
    ).fetchall()
    return (hierarchy or load_hierarchy(conn)).with_ancestors(row["domain_cd"] for row in rows)
