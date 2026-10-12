"""봉인된 정책 판을 JSON 문서 하나로 내보내기.

규칙 · 표현 · 표준용어는 같은 순간에 함께 봉인된 한 판이라 한 문서에 담음. 파일을
나누면 서로 다른 판의 사본이 섞여도 확인 불가.

사본(`snapshot`)은 가공 없이 그대로 싣는다. 컬럼을 고르거나 모양을 바꾸면 봉인
당시 판정이 읽던 것과 달라지고, `digest` 로 대조할 근거도 사라지기 때문.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import psycopg

from . import policy_repository as repo

#: 문서 형식의 이름과 판. 받는 쪽이 모양을 판단하는 기준이라, 키를 빼거나 의미를
#: 바꾸면 판 번호를 올려야 함. 키 추가만은 같은 판으로 허용.
FORMAT = "ardp.governance.policy/1"


class PolicyNotFound(LookupError):
    """요청한 판이 없거나, 봉인된 판이 하나도 없음."""


def build_document(
    version: dict[str, Any],
    rules: list[dict[str, Any]],
    expressions: list[dict[str, Any]],
    terms: list[dict[str, Any]],
    recomputed_digest: str,
) -> dict[str, Any]:
    """판 한 행과 사본들로 내보낼 문서.

    `digest.verified` 는 저장된 사본으로 다시 계산한 지문이 봉인 때 기록한 지문과
    같은지 여부. 사본 개수가 판에 기록된 개수와 다를 때도 거짓. `009` 이전 판은
    `term_count` 가 NULL 이라 용어 개수는 대조 대상에서 제외.

    Args:
        version: `gov_policy_version` 한 행.
        rules: 그 판의 규칙 사본. `rule_id` 오름차순.
        expressions: 그 판의 표현 사본. `expression_id` 오름차순.
        terms: 그 판의 표준용어 사본. `term_id` 오름차순.
        recomputed_digest: 저장된 사본으로 다시 계산한 지문.

    Returns:
        JSON 으로 직렬화할 수 있는 dict.
    """
    sealed_at = version["sealed_at"]
    term_count = version.get("term_count")
    counts_match = (
        len(rules) == version["rule_count"]
        and len(expressions) == version["expression_count"]
        and (term_count is None or len(terms) == term_count)
    )
    return {
        "format": FORMAT,
        "policy_version": version["policy_version"],
        "sealed_at": sealed_at.isoformat() if isinstance(sealed_at, datetime) else sealed_at,
        "sealed_by": version["sealed_by"],
        "note": version["note"],
        "digest": {
            "algorithm": "md5",
            "value": version["digest"],
            "verified": counts_match and recomputed_digest == version["digest"],
        },
        "counts": {"terms": len(terms), "rules": len(rules), "expressions": len(expressions)},
        "terms": terms,
        "rules": rules,
        "expressions": expressions,
    }


def export(conn: psycopg.Connection, version: str | None = None) -> dict[str, Any]:
    """판 하나를 문서로 조립.

    Args:
        conn: `dict_row` 로 연 커넥션. 읽기만 수행.
        version: 판 이름. 미지정 시 가장 최근에 봉인된 판(`sealed_at` 기준).

    Raises:
        PolicyNotFound: 그 이름의 판이 없거나, 봉인된 판이 하나도 없을 때.
    """
    name = version or repo.current_version(conn)
    if not name:
        raise PolicyNotFound("봉인된 판이 없다 — `release` 를 먼저 실행")
    row = repo.get_version(conn, name)
    if row is None:
        raise PolicyNotFound(f"판 {name!r} 이 없다")
    return build_document(
        row,
        repo.rules_of(conn, name),
        repo.expressions_of(conn, name),
        repo.terms_of(conn, name),
        repo.digest_of_copies(conn, name),
    )


__all__ = ["FORMAT", "PolicyNotFound", "build_document", "export"]
