"""용어·표현의 규칙. 질의는 `repository` 가 수행한다.

라우트에 규칙을 두면 같은 판단이 화면 수만큼 복제되기 때문.
"""

from __future__ import annotations

from typing import Any

from psycopg.errors import ForeignKeyViolation
from psycopg_pool import ConnectionPool

from . import repository as repo
from .db import reading, writing
from .errors import (
    DeletionConflict,
    DuplicateExpression,
    DuplicateTerm,
    InvalidQuery,
    InvalidStatus,
    NotFound,
    UnknownCode,
)

#: 화면에서 지정 가능한 상태. `CANDIDATE` 는 제외한다. 후보는 Domain Agent 가
#: 발견 시 생성하는 상태이고, 승인된 항목을 되돌려 만드는 값이 아니기 때문.
ASSIGNABLE = {"ACTIVE", "INACTIVE", "REJECTED"}

#: 상태 어휘. DB 의 `*_status_known` CHECK 와 일치 필요.
STATUSES = ("CANDIDATE", "ACTIVE", "INACTIVE", "REJECTED")

MAX_PAGE_SIZE = 200


class TermService:
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def delete_term(self, term_id: int) -> None:
        """용어와 소속 표현을 함께 지운다.

        `ACTIVE` 는 지울 수 없다. 쓰이고 있는 용어가 사라지면 그 용어로 판정된 과거
        기록과 그 용어를 가리키던 규칙이 가리킬 곳을 잃기 때문. 비활성화는 별도
        작업이라 여기서 자동으로 수행하지 않는다.

        Raises:
            NotFound: 용어가 없을 때.
            DeletionConflict: `ACTIVE` 이거나 다른 용어·규칙이 참조할 때.
        """
        try:
            with writing(self._pool) as conn:
                if repo.delete_term(conn, term_id):
                    return
                # 지우지 못한 이유가 부재인지 활성인지는 여기서만 갈린다.
                if repo.get_term(conn, term_id) is None:
                    raise NotFound(f"용어 {term_id} 이 없다")
                raise DeletionConflict("활성 용어는 삭제할 수 없습니다. 먼저 비활성화해 주세요.")
        except ForeignKeyViolation as exc:
            raise DeletionConflict(
                "다른 용어나 규칙에서 참조하는 용어는 삭제할 수 없습니다."
            ) from exc

    def delete_expression(self, expression_id: int) -> None:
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
        return {"items": rows, "total": total, "page": page, "size": size}

    def get_term(self, term_id: int) -> dict[str, Any]:
        with reading(self._pool) as conn:
            term = repo.get_term(conn, term_id)
            if term is None:
                raise NotFound(f"용어 {term_id} 이 없다")
            term["expressions"] = repo.expressions_of(conn, term_id)
        return term

    def term_history(
        self, term_id: int, *, page: int = 1, size: int = 20, expression_id: int | None = None
    ) -> dict[str, Any]:
        """용어와 소속 표현의 변경 이력을 페이지 단위로 반환한다."""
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
        """용어를 등록한다.

        중복을 미리 확인한다. DB 유일 인덱스가 최종 방어선이지만 위반 시 제약
        이름만 올라와 화면이 중복 대상을 안내할 수 없기 때문.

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

    def propose_term(
        self,
        *,
        domain_cd: str,
        term_nm: str,
        description: str,
        run_id: str,
        evidence: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Domain Agent 가 발견한 후보 용어를 근거와 함께 등록한다.

        후보와 근거를 한 트랜잭션에서 쓴다. 근거 없이 남은 후보는 왜 제안됐는지
        답할 수 없고, 그 답은 마스터가 아니라 `gov_evidence` 가 갖기 때문 (008).

        `_check_assignable` 을 거치지 않는 유일한 생성 경로다. 화면 등록은 후보를
        만들 수 없고(ASSIGNABLE), 후보는 이 경로로만 들어온다.

        Raises:
            UnknownCode: 코드표에 없는 도메인이거나 없는 `ref_type` 일 때.
            DuplicateTerm: 같은 도메인에 같은 용어명이 있을 때.
        """
        with writing(self._pool) as conn:
            if not repo.code_exists(conn, "gov_domain", "domain_cd", domain_cd):
                raise UnknownCode(f"없는 도메인이다: {domain_cd}")
            if repo.find_term_by_name(conn, domain_cd, term_nm) is not None:
                raise DuplicateTerm(f"{domain_cd} 에 이미 있는 용어명이다: {term_nm}")
            _check_ref_types(conn, evidence)

            created = repo.insert_candidate_term(
                conn,
                domain_cd=domain_cd,
                term_nm=term_nm,
                description=description,
                run_id=run_id,
            )
            for item in evidence:
                repo.insert_evidence(conn, term_id=created["term_id"], run_id=run_id, **item)
        return self.get_term(created["term_id"])

    def propose_expression(
        self,
        term_id: int,
        *,
        expression: str,
        expression_type: str,
        run_id: str,
        evidence: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Domain Agent 가 발견한 후보 표현을 근거와 함께 등록한다.

        Raises:
            NotFound: 용어가 없을 때.
            UnknownCode: 없는 표현 유형이거나 없는 `ref_type` 일 때.
            DuplicateExpression: 이 용어에 같은 표현이 있을 때.
        """
        with writing(self._pool) as conn:
            if repo.get_term(conn, term_id) is None:
                raise NotFound(f"용어 {term_id} 이 없다")
            if not repo.code_exists(
                conn, "gov_expression_type", "expression_type", expression_type
            ):
                raise UnknownCode(f"없는 표현 유형이다: {expression_type}")
            if repo.find_expression(conn, term_id, expression) is not None:
                raise DuplicateExpression(f"이 용어에 이미 있는 표현이다: {expression}")
            _check_ref_types(conn, evidence)

            created = repo.insert_candidate_expression(
                conn,
                term_id=term_id,
                expression=expression,
                expression_type=expression_type,
                run_id=run_id,
            )
            for item in evidence:
                repo.insert_evidence(
                    conn, expression_id=created["expression_id"], run_id=run_id, **item
                )
            return repo.get_expression(conn, created["expression_id"])

    def update_term(self, term_id: int, changes: dict[str, Any]) -> dict[str, Any]:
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
        """표현의 상태를 전환한다.

        비활성화 사유를 보존할 때 사용한다.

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


def _check_ref_types(conn: Any, evidence: list[dict[str, Any]]) -> None:
    """근거의 `ref_type` 이 코드표에 있는지 확인한다.

    FK 가 최종 방어선이지만 위반 시 제약 이름만 올라와 어느 값이 틀렸는지 못
    알리기 때문. 같은 값이 여럿이면 한 번만 확인한다.
    """
    for ref_type in {item["ref_type"] for item in evidence}:
        if not repo.code_exists(conn, "gov_ref_type", "ref_type", ref_type):
            raise UnknownCode(f"없는 근거 유형이다: {ref_type}")


def _check_assignable(status: str) -> None:
    if status not in ASSIGNABLE:
        allowed = ", ".join(sorted(ASSIGNABLE))
        raise InvalidStatus(f"지정할 수 없는 상태: {status}. {allowed} 중 하나여야 한다")


__all__ = ["ASSIGNABLE", "MAX_PAGE_SIZE", "TermService"]
