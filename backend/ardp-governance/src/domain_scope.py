"""도메인 코드의 계층과 하위 검색 범위 계산.

부모는 코드 형식 규칙과 산업 중분류 대응표(`IND_DIVISION_PARENT`)로 결정.
"""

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
    """직계 부모 후보 코드. 등록 여부는 미확인.

    `IND-` · `TEC-` · `BFN-` 의 알려진 숫자 형식만 해석하고 그 외는 `None`. 앞자리 0 보존.
    """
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
    """등록 코드의 부모·자식 연결. `build_hierarchy` 로 생성."""

    parents: dict[str, str | None]
    children: dict[str, list[str]]

    def with_ancestors(self, codes: Iterable[str]) -> list[str]:
        """주어진 코드와 등록된 조상 전체(정렬). 형제 가지와 미등록 부모는 미포함."""
        found: set[str] = set()
        for code in codes:
            current: str | None = code
            while current is not None and current not in found:
                found.add(current)
                current = self.parents.get(current)
        return sorted(found)

    def subtree_codes(self, code: str) -> list[str]:
        """자신과 등록된 자손 전체(정렬). 미등록·옛 코드는 자신만 반환해 정확 일치 조회."""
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
    """등록 코드로 계층 구성. 직계 부모가 미등록이면 최상위로 취급하고 상위 조상으로 미연결."""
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
    """DB 의 전체 도메인 코드로 계층 구성. 비활성 코드도 포함.

    중간 부모가 빠지면 하위 검색이 그 아래에서 끊기기 때문.
    """
    rows = conn.execute(_DOMAIN_CODES_SQL).fetchall()
    return build_hierarchy(row["domain_cd"] for row in rows)


def subtree_codes(conn: psycopg.Connection, code: str) -> list[str]:
    """DB 계층 기준 `DomainHierarchy.subtree_codes`."""
    return load_hierarchy(conn).subtree_codes(code)
