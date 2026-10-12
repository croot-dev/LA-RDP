"""봉인된 정책 판의 SQL. 문서 조립은 `policy_export.py` 담당."""

from __future__ import annotations

from typing import Any

import psycopg

#: 봉인 당시의 지문을 저장된 사본으로 다시 계산하는 식. `ardp.seal_policy()` 와 같은
#: 식이어야 비교가 성립하므로, 그 함수를 고치면 이 식도 같이 수정 필요.
#: 사본이 `to_jsonb(뷰의 행)` 그대로라 `snapshot::text` 가 봉인 때의 문자열과 같음.
_DIGEST_OF_COPIES = """
    SELECT md5(coalesce(string_agg(s, E'\\n' ORDER BY s), ''))
      FROM (
            SELECT 'R' || rule_id || snapshot::text AS s
              FROM ardp.gov_policy_rule WHERE policy_version = %(v)s
             UNION ALL
            SELECT 'E' || expression_id || snapshot::text
              FROM ardp.gov_policy_expression WHERE policy_version = %(v)s
             UNION ALL
            SELECT 'T' || term_id || snapshot::text
              FROM ardp.gov_policy_term WHERE policy_version = %(v)s
           ) AS all_rows(s)
"""


def current_version(conn: psycopg.Connection) -> str | None:
    """가장 최근에 봉인된 판(`sealed_at` 기준)의 이름. 봉인된 판이 없으면 `None`.

    마지막 봉인 이후의 마스터 변경은 미반영. 이미 있는 판과 같은 내용을 다시 봉인하면
    `seal_policy` 가 새 행 없이 옛 판을 돌려주므로, 그 경우 이 값과 불일치.
    """
    row = conn.execute("SELECT ardp.current_policy_version() AS v").fetchone()
    return row["v"] if row else None


def get_version(conn: psycopg.Connection, version: str) -> dict[str, Any] | None:
    """판 한 행. 없으면 `None`."""
    return conn.execute(
        "SELECT policy_version, sealed_at, sealed_by, note, digest,"
        "       rule_count, expression_count, term_count"
        "  FROM ardp.gov_policy_version WHERE policy_version = %s",
        (version,),
    ).fetchone()


def rules_of(conn: psycopg.Connection, version: str) -> list[dict[str, Any]]:
    """그 판의 규칙 사본. `rule_id` 오름차순."""
    rows = conn.execute("SELECT snapshot FROM ardp.rules_of(%s)", (version,)).fetchall()
    return [row["snapshot"] for row in rows]


def expressions_of(conn: psycopg.Connection, version: str) -> list[dict[str, Any]]:
    """그 판의 표현 사본. `expression_id` 오름차순."""
    rows = conn.execute("SELECT snapshot FROM ardp.expressions_of(%s)", (version,)).fetchall()
    return [row["snapshot"] for row in rows]


def terms_of(conn: psycopg.Connection, version: str) -> list[dict[str, Any]]:
    """그 판의 표준용어 사본. `term_id` 오름차순. `009` 이전 판은 빈 목록."""
    rows = conn.execute("SELECT snapshot FROM ardp.terms_of(%s)", (version,)).fetchall()
    return [row["snapshot"] for row in rows]


def digest_of_copies(conn: psycopg.Connection, version: str) -> str:
    """저장된 사본으로 다시 계산한 지문."""
    return conn.execute(_DIGEST_OF_COPIES, {"v": version}).fetchone()["md5"]


__all__ = [
    "current_version",
    "digest_of_copies",
    "expressions_of",
    "get_version",
    "rules_of",
    "terms_of",
]
