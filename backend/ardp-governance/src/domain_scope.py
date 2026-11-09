"""코드 규칙과 IND 예외 Map으로 도메인 계층·검색 범위를 계산한다."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .industry_parents import IND_DIVISION_PARENT

if TYPE_CHECKING:
    import psycopg

_DOMAIN_CODES_SQL = "SELECT domain_cd FROM ardp.gov_domain"


def parent_of(
    code: str, *, industry_parents: Mapping[str, str] = IND_DIVISION_PARENT
) -> str | None:
    """직계 부모 후보. 알려진 숫자 형식만 해석하고 앞자리 0을 보존한다."""
    axis, _, body = code.partition("-")
    if axis == "IND":
        if re.fullmatch(r"[0-9]{2}", body):
            section = industry_parents.get(body)
            return f"IND-{section}" if section else None
        if re.fullmatch(r"[0-9]{3,5}", body):
            return code[:-1]
    elif axis == "TEC":
        if re.fullmatch(r"[0-9]{4}", body):
            return f"TEC-{body[:1]}"
        if re.fullmatch(r"[0-9]{6}", body):
            return code[:-2]
    elif axis == "BFN" and re.fullmatch(r"(?:[0-9]{4}|[0-9]{6})", body):
        return code[:-2]
    return None


@dataclass
class DomainHierarchy:
    parents: dict[str, str | None]
    children: dict[str, list[str]]

    def with_ancestors(self, codes: Iterable[str]) -> list[str]:
        """주어진 코드와 등록된 모든 조상. 다른 가지와 미등록 부모를 추가하지 않는다."""
        found: set[str] = set()
        for code in codes:
            current: str | None = code
            while current is not None and current not in found:
                found.add(current)
                current = self.parents.get(current)
        return sorted(found)

    def subtree_codes(self, code: str) -> list[str]:
        """자신과 등록된 자손. 미등록·옛 코드는 기존처럼 정확 일치로 조회한다."""
        found: set[str] = set()
        pending = [code]
        while pending:
            current = pending.pop()
            if current in found:
                continue
            found.add(current)
            pending.extend(self.children.get(current, ()))
        return sorted(found)


def build_hierarchy(codes: Iterable[str]) -> DomainHierarchy:
    """등록된 직계 부모만 연결한다. 중간 코드가 없으면 다른 조상으로 건너뛰지 않는다."""
    registered = set(codes)
    parents: dict[str, str | None] = {}
    children: dict[str, list[str]] = {}
    for code in sorted(registered):
        candidate = parent_of(code)
        parent = candidate if candidate in registered else None
        parents[code] = parent
        if parent:
            children.setdefault(parent, []).append(code)
    return DomainHierarchy(parents, children)


def load_hierarchy(conn: psycopg.Connection) -> DomainHierarchy:
    """비활성 코드도 읽어 중간 부모가 하위 검색에서 빠지지 않게 한다."""
    rows = conn.execute(_DOMAIN_CODES_SQL).fetchall()
    return build_hierarchy(row["domain_cd"] for row in rows)


def subtree_codes(conn: psycopg.Connection, code: str) -> list[str]:
    return load_hierarchy(conn).subtree_codes(code)
