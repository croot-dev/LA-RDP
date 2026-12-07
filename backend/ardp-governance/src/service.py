"""용어·표현 관리의 검증과 트랜잭션. 질의는 `repository` 담당.

라우트에 판단을 두면 같은 판단이 화면 수만큼 복제되기 때문.
"""

from __future__ import annotations

from typing import Any

from psycopg.errors import ForeignKeyViolation
from psycopg_pool import ConnectionPool

from . import repository as repo
from .db import reading, writing
from .domain_options import domain_options
from .errors import (
    DeletionConflict,
    DuplicateExpression,
    DuplicateTerm,
    InvalidQuery,
    InvalidStatus,
    NotFound,
    UnknownCode,
)

#: 화면에서 지정 가능한 상태. `CANDIDATE` 제외. 후보는 Domain Agent 가 발견 시
#: 생성하는 상태이고, 승인된 항목을 되돌려 만드는 값이 아니기 때문.
ASSIGNABLE = {"ACTIVE", "INACTIVE", "REJECTED"}

#: 상태 어휘. DB 의 `*_status_known` CHECK 와 일치 필요.
STATUSES = ("CANDIDATE", "ACTIVE", "INACTIVE", "REJECTED")

#: 목록·이력 페이지 크기 상한.
MAX_PAGE_SIZE = 200


class TermService:
    """용어·표현 서비스. 메서드마다 풀에서 연결을 빌려 한 트랜잭션으로 처리."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def delete_term(self, term_id: int) -> None:
        """용어와 소속 표현 삭제.

        `ACTIVE` 는 삭제 불가. 쓰이는 용어가 사라지면 그 용어로 판정된 과거 기록과
        그 용어를 가리키던 규칙이 대상을 잃기 때문. 비활성화는 별도 작업이라 자동
        수행하지 않음.

        Raises:
            NotFound: 용어가 없을 때.
            DeletionConflict: `ACTIVE` 이거나 다른 용어·규칙이 참조할 때.
        """
        try:
            with writing(self._pool) as conn:
                if repo.delete_term(conn, term_id):
                    return
                # 삭제 실패 원인(부재 · 활성) 구분.
                if repo.get_term(conn, term_id) is None:
                    raise NotFound(f"용어 {term_id} 이 없다")
                raise DeletionConflict("활성 용어는 삭제할 수 없습니다. 먼저 비활성화해 주세요.")
        except ForeignKeyViolation as exc:
            raise DeletionConflict(
                "다른 용어나 규칙에서 참조하는 용어는 삭제할 수 없습니다."
            ) from exc

    def delete_expression(self, expression_id: int) -> None:
        """표현 삭제. 상태와 무관하게 삭제 가능.

        Raises:
            NotFound: 표현이 없을 때.
            DeletionConflict: 다른 기록이 참조할 때.
        """
        try:
            with writing(self._pool) as conn:
                if not repo.delete_expression(conn, expression_id):
                    raise NotFound(f"표현 {expression_id} 이 없다")
        except ForeignKeyViolation as exc:
            raise DeletionConflict("다른 기록에서 참조하는 표현은 삭제할 수 없습니다.") from exc

    # ── 조회 ────────────────────────────────────────────────────────
    def list_terms(
        self,
        *,
        q: str = "",
        domain_cd: str = "",
        statuses: list[str] | None = None,
        sort: str = "updated_at",
        desc: bool = True,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        """용어 목록 한 페이지와 도메인 선택지.

        Raises:
            InvalidQuery: `size` 상한 초과, 정렬 불가 컬럼, 상태 어휘 밖의 값일 때.
        """
        if size > MAX_PAGE_SIZE:
            raise InvalidQuery(f"size 는 {MAX_PAGE_SIZE} 이하다 — 받은 값 {size}")
        if sort not in repo.SORTABLE:
            raise InvalidQuery(f"정렬할 수 없는 컬럼: {sort} — {', '.join(sorted(repo.SORTABLE))}")
        wanted = list(dict.fromkeys(statuses or []))
        unknown = [value for value in wanted if value not in STATUSES]
        if unknown:
            raise InvalidQuery(
                f"모르는 상태: {', '.join(unknown)}. {', '.join(STATUSES)} 중 하나여야 한다"
            )

        with reading(self._pool) as conn:
            rows, total = repo.list_terms(
                conn,
                q=q,
                domain_cd=domain_cd,
                statuses=wanted,
                sort=sort,
                desc=desc,
                limit=size,
                offset=(page - 1) * size,
            )
            domain_cds = domain_options(conn, "terms")
        return {"items": rows, "total": total, "page": page, "size": size, "domain_cds": domain_cds}

    def get_term(self, term_id: int) -> dict[str, Any]:
        """용어 상세와 소속 표현 전체(후보 포함).

        Raises:
            NotFound: 용어가 없을 때.
        """
        with reading(self._pool) as conn:
            term = repo.get_term(conn, term_id)
            if term is None:
                raise NotFound(f"용어 {term_id} 이 없다")
            term["expressions"] = repo.expressions_of(conn, term_id)
        return term

    def term_history(
        self, term_id: int, *, page: int = 1, size: int = 20, expression_id: int | None = None
    ) -> dict[str, Any]:
        """용어와 소속 표현의 변경 이력 한 페이지.

        Raises:
            InvalidQuery: `page` 또는 `size` 가 범위를 벗어날 때.
            NotFound: 용어가 없을 때.
        """
        if page < 1 or not 1 <= size <= MAX_PAGE_SIZE:
            raise InvalidQuery(f"page는 1 이상, size는 1~{MAX_PAGE_SIZE}여야 합니다.")
        with reading(self._pool) as conn:
            if repo.get_term(conn, term_id) is None:
                raise NotFound(f"용어 {term_id} 이 없다")
            rows, total = repo.term_history(
                conn, term_id, limit=size, offset=(page - 1) * size, expression_id=expression_id
            )
        return {
            "items": rows,
            "total": total,
            "page": page,
            "size": size,
            "total_pages": max(1, (total + size - 1) // size),
        }

    def domains(self) -> list[dict[str, Any]]:
        with reading(self._pool) as conn:
            return repo.domains(conn)

    def expression_types(self) -> list[dict[str, Any]]:
        with reading(self._pool) as conn:
            return repo.expression_types(conn)

    def origins(self) -> list[dict[str, Any]]:
        with reading(self._pool) as conn:
            return repo.origins(conn)

    # ── 용어 ────────────────────────────────────────────────────────
    def create_term(self, *, domain_cd: str, term_nm: str, description: str) -> dict[str, Any]:
        """용어 등록.

        중복을 미리 확인. DB 유일 인덱스가 최종 방어선이지만 위반 시 제약 이름만
        올라와 화면이 중복 대상을 안내할 수 없기 때문.

        Raises:
            UnknownCode: 코드표에 없는 도메인일 때.
            DuplicateTerm: 같은 도메인에 같은 용어명이 있을 때.
        """
        with writing(self._pool) as conn:
            if not repo.code_exists(conn, "gov_domain", "domain_cd", domain_cd):
                raise UnknownCode(f"없는 도메인이다: {domain_cd}")
            if repo.find_term_by_name(conn, domain_cd, term_nm) is not None:
                raise DuplicateTerm(f"{domain_cd} 에 이미 있는 용어명이다: {term_nm}")
            created = repo.insert_term(
                conn, domain_cd=domain_cd, term_nm=term_nm, description=description
            )
        return self.get_term(created["term_id"])

    def update_term(self, term_id: int, changes: dict[str, Any]) -> dict[str, Any]:
        """전달된 필드만 수정. 값이 `None` 인 필드는 미변경.

        Raises:
            NotFound: 용어가 없을 때.
            DuplicateTerm: 바꿀 이름이 같은 도메인에 이미 있을 때.
        """
        given = {k: v for k, v in changes.items() if v is not None}
        if not given:
            return self.get_term(term_id)

        with writing(self._pool) as conn:
            current = repo.get_term(conn, term_id)
            if current is None:
                raise NotFound(f"용어 {term_id} 이 없다")

            # 이름 변경 시 같은 도메인의 다른 용어와 충돌 가능.
            new_name = given.get("term_nm")
            if new_name and new_name != current["term_nm"]:
                clash = repo.find_term_by_name(conn, current["domain_cd"], new_name)
                if clash is not None and clash != term_id:
                    raise DuplicateTerm(
                        f"{current['domain_cd']} 에 이미 있는 용어명이다: {new_name}"
                    )
            repo.update_term(conn, term_id, given)
        return self.get_term(term_id)

    def change_term_status(self, term_id: int, status: str, comment: str | None) -> dict[str, Any]:
        """용어 상태 전환. 규칙과 달리 현재 상태별 전환 제한 없음.

        Raises:
            InvalidStatus: `ASSIGNABLE` 밖의 상태일 때.
            NotFound: 용어가 없을 때.
        """
        _check_assignable(status)
        with writing(self._pool) as conn:
            if repo.get_term(conn, term_id) is None:
                raise NotFound(f"용어 {term_id} 이 없다")
            repo.set_term_status(conn, term_id, status, comment)
        return self.get_term(term_id)

    # ── 표현 ────────────────────────────────────────────────────────
    def add_expression(
        self, term_id: int, *, expression: str, expression_type: str, status: str = "ACTIVE"
    ) -> dict[str, Any]:
        """`LEGACY` 표현 추가.

        Raises:
            InvalidStatus: `ASSIGNABLE` 밖의 상태일 때.
            NotFound: 용어가 없을 때.
            UnknownCode: 코드표에 없는 표현 유형일 때.
            DuplicateExpression: 같은 용어에 같은 표현이 있을 때.
        """
        _check_assignable(status)
        with writing(self._pool) as conn:
            if repo.get_term(conn, term_id) is None:
                raise NotFound(f"용어 {term_id} 이 없다")
            if not repo.code_exists(
                conn, "gov_expression_type", "expression_type", expression_type
            ):
                raise UnknownCode(f"없는 표현 유형이다: {expression_type}")
            if repo.find_expression(conn, term_id, expression) is not None:
                raise DuplicateExpression(f"이 용어에 이미 있는 표현이다: {expression}")
            created = repo.insert_expression(
                conn,
                term_id=term_id,
                expression=expression,
                expression_type=expression_type,
                status=status,
            )
            return repo.get_expression(conn, created["expression_id"])

    def update_expression(self, expression_id: int, changes: dict[str, Any]) -> dict[str, Any]:
        """전달된 필드만 수정. 값이 `None` 인 필드는 미변경.

        Raises:
            NotFound: 표현이 없을 때.
            UnknownCode: 코드표에 없는 표현 유형일 때.
            DuplicateExpression: 바꿀 표현이 같은 용어에 이미 있을 때.
        """
        given = {k: v for k, v in changes.items() if v is not None}
        with writing(self._pool) as conn:
            current = repo.get_expression(conn, expression_id)
            if current is None:
                raise NotFound(f"표현 {expression_id} 이 없다")
            if not given:
                return current

            new_type = given.get("expression_type")
            if new_type and not repo.code_exists(
                conn, "gov_expression_type", "expression_type", new_type
            ):
                raise UnknownCode(f"없는 표현 유형이다: {new_type}")

            new_text = given.get("expression")
            if new_text and new_text != current["expression"]:
                clash = repo.find_expression(conn, current["term_id"], new_text)
                if clash is not None and clash != expression_id:
                    raise DuplicateExpression(f"이 용어에 이미 있는 표현이다: {new_text}")

            repo.update_expression(conn, expression_id, given)
            return repo.get_expression(conn, expression_id)

    def change_expression_status(
        self, expression_id: int, status: str, comment: str | None
    ) -> dict[str, Any]:
        """표현 상태 전환. 검토 의견으로 비활성화 사유 보존.

        Raises:
            InvalidStatus: `ASSIGNABLE` 밖의 상태일 때.
            NotFound: 표현이 없을 때.
        """
        _check_assignable(status)
        with writing(self._pool) as conn:
            if repo.get_expression(conn, expression_id) is None:
                raise NotFound(f"표현 {expression_id} 이 없다")
            repo.set_expression_status(conn, expression_id, status, comment)
            return repo.get_expression(conn, expression_id)


def _check_assignable(status: str) -> None:
    if status not in ASSIGNABLE:
        allowed = ", ".join(sorted(ASSIGNABLE))
        raise InvalidStatus(f"지정할 수 없는 상태: {status}. {allowed} 중 하나여야 한다")


__all__ = ["ASSIGNABLE", "MAX_PAGE_SIZE", "TermService"]
