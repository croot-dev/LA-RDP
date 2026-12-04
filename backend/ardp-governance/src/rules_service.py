"""규칙 검토의 검증과 트랜잭션. 질의는 `rules_repository` 담당.

규칙은 화면에서 만들지 않음. Domain Agent 가 `CANDIDATE` 로 넣은 규칙의 조회 · 상태
전환 · 삭제만 제공하고 생성 · 내용 수정은 없음.
설계: `docs/design/0004-governance-rule-management.md`.
"""

from __future__ import annotations

from typing import Any

from psycopg.errors import ForeignKeyViolation, RaiseException
from psycopg_pool import ConnectionPool

from . import rules_repository as repo
from .db import reading, writing
from .domain_options import domain_options
from .errors import DeletionConflict, InvalidQuery, InvalidStatus, NotFound

#: 목록 · 근거 · 이력 페이지 크기 상한.
MAX_PAGE_SIZE = 200

#: 상태 어휘. DB 의 `gov_rule_status_known` CHECK 와 일치해야 한다.
STATUSES = ("CANDIDATE", "ACTIVE", "INACTIVE", "REJECTED")

#: 현재 상태별 허용 다음 상태. `CANDIDATE` 로 돌아가는 전환은 없음. 후보는 Domain
#: Agent 의 발견 결과이지 사용자가 만드는 상태가 아니기 때문.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "CANDIDATE": frozenset({"ACTIVE", "REJECTED"}),
    "ACTIVE": frozenset({"INACTIVE"}),
    "INACTIVE": frozenset({"ACTIVE"}),
    "REJECTED": frozenset({"ACTIVE"}),
}

#: 의견 필수 전환 대상. 반려 · 비활성화는 기준을 쓰지 않기로 한 판단이라, 사유가
#: 없으면 다음 검토자가 같은 규칙을 다시 승인할 수 있기 때문.
COMMENT_REQUIRED = frozenset({"REJECTED", "INACTIVE"})


class RuleService:
    """규칙 서비스. 메서드마다 풀에서 연결을 빌려 한 트랜잭션으로 처리."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    # ── 조회 ────────────────────────────────────────────────────────
    def list_rules(
        self,
        *,
        q: str = "",
        domain_cd: str = "",
        rule_policy: str = "",
        rule_type: str = "",
        statuses: list[str] | None = None,
        term_id: int | None = None,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        """규칙 목록 한 페이지와 도메인 선택지. 정렬은 최신 수정순 고정.

        Raises:
            InvalidQuery: `size` 가 상한을 넘거나 상태 어휘 밖의 값일 때.
        """
        if size > MAX_PAGE_SIZE:
            raise InvalidQuery(f"size 는 {MAX_PAGE_SIZE} 이하다 — 받은 값 {size}")

        wanted = list(dict.fromkeys(statuses or []))
        unknown = [value for value in wanted if value not in STATUSES]
        if unknown:
            raise InvalidQuery(
                f"모르는 상태: {', '.join(unknown)}. {', '.join(STATUSES)} 중 하나여야 한다"
            )

        with reading(self._pool) as conn:
            rows, total = repo.list_rules(
                conn,
                q=q,
                domain_cd=domain_cd,
                rule_policy=rule_policy,
                rule_type=rule_type,
                statuses=wanted,
                term_id=term_id,
                limit=size,
                offset=(page - 1) * size,
            )
            domain_cds = domain_options(conn, "rules")
        return {**_page(rows, total, page, size), "domain_cds": domain_cds}

    def get_rule(self, rule_id: int) -> dict[str, Any]:
        """규칙 상세.

        Raises:
            NotFound: 규칙이 없을 때.
        """
        with reading(self._pool) as conn:
            rule = repo.get_rule(conn, rule_id)
        if rule is None:
            raise NotFound(f"규칙 {rule_id} 이 없다")
        return rule

    def evidences(self, rule_id: int, *, page: int = 1, size: int = 20) -> dict[str, Any]:
        """규칙의 발견 근거 한 페이지.

        Raises:
            InvalidQuery: `page` 또는 `size` 가 범위를 벗어날 때.
            NotFound: 규칙이 없을 때.
        """
        _check_page(page, size)
        with reading(self._pool) as conn:
            if not repo.rule_exists(conn, rule_id):
                raise NotFound(f"규칙 {rule_id} 이 없다")
            rows, total = repo.evidences_of(conn, rule_id, limit=size, offset=(page - 1) * size)
        return _page(rows, total, page, size)

    def history(self, rule_id: int, *, page: int = 1, size: int = 20) -> dict[str, Any]:
        """규칙의 변경 이력 한 페이지. 최신순.

        Raises:
            InvalidQuery: `page` 또는 `size` 가 범위를 벗어날 때.
            NotFound: 규칙이 없을 때.
        """
        _check_page(page, size)
        with reading(self._pool) as conn:
            if not repo.rule_exists(conn, rule_id):
                raise NotFound(f"규칙 {rule_id} 이 없다")
            rows, total = repo.rule_history(conn, rule_id, limit=size, offset=(page - 1) * size)
        return _page(rows, total, page, size)

    def rule_policies(self) -> list[dict[str, Any]]:
        with reading(self._pool) as conn:
            return repo.rule_policies(conn)

    def rule_types(self) -> list[dict[str, Any]]:
        with reading(self._pool) as conn:
            return repo.rule_types(conn)

    # ── 변경 ────────────────────────────────────────────────────────
    def change_status(self, rule_id: int, status: str, comment: str | None) -> dict[str, Any]:
        """상태 전환과 검토 의견 기록.

        같은 상태 재요청은 변경 없이 현재 값 반환. 검토 시각을 다시 기록하면 판단 없는
        재요청이 이력에 검토로 남기 때문. 의견 필수 검증은 이 경우에도 유지.

        허용 여부는 서버가 읽은 현재 상태로 판정. 요청에 기대 상태가 없으므로 화면이
        본 값과 어긋나면 여기서 거절.

        Args:
            rule_id: 대상 규칙.
            status: 바꿀 상태. 현재 상태의 `ALLOWED_TRANSITIONS` 안이어야 함.
            comment: 검토 의견. 반려 · 비활성화에서는 공백만으로 불가.

        Returns:
            변경 후의 규칙 상세.

        Raises:
            InvalidStatus: 상태 어휘 밖이거나 허용되지 않는 전환일 때, 의견이 필요한
                전환에 내용이 없을 때, 근거 없는 AGENT 규칙일 때.
            NotFound: 규칙이 없을 때.
        """
        if status not in STATUSES:
            raise InvalidStatus(f"모르는 상태: {status}. {', '.join(STATUSES)} 중 하나여야 한다")

        trimmed = comment.strip() if comment else ""
        if status in COMMENT_REQUIRED and not trimmed:
            raise InvalidStatus(f"{status} 로 바꾸려면 검토 의견이 필요하다")

        try:
            with writing(self._pool) as conn:
                current = repo.get_rule(conn, rule_id)
                if current is None:
                    raise NotFound(f"규칙 {rule_id} 이 없다")
                if current["status"] == status:
                    return current

                allowed = ALLOWED_TRANSITIONS.get(current["status"], frozenset())
                if status not in allowed:
                    raise InvalidStatus(
                        f"{current['status']} 에서 {status} 로는 바꿀 수 없다"
                        f" — 가능한 상태: {', '.join(sorted(allowed)) or '없음'}"
                    )
                repo.set_rule_status(conn, rule_id, status, trimmed or None)
        except RaiseException as exc:
            # 근거 필수 트리거는 DEFERRED 라 `writing` 종료(커밋) 시점에 발생.
            if "agent_needs_evidence()" not in (exc.diag.context or ""):
                raise
            raise InvalidStatus(
                "발견 근거가 없는 AGENT 규칙은 상태를 변경할 수 없습니다. 근거를 확인해 주세요."
            ) from exc
        return self.get_rule(rule_id)

    def delete_rule(self, rule_id: int) -> None:
        """규칙과 연결된 근거 삭제.

        `ACTIVE` 는 삭제 불가. 판정에 쓰이는 기준이 사라지면 그 기준으로 내려진 과거
        판정이 대상을 잃기 때문. 비활성화는 별도 작업이라 자동 수행하지 않음.

        Raises:
            NotFound: 규칙이 없을 때.
            DeletionConflict: `ACTIVE` 이거나 다른 기록이 참조할 때.
        """
        try:
            with writing(self._pool) as conn:
                if repo.delete_rule(conn, rule_id):
                    return
                # 삭제 실패 원인(부재 · 활성) 구분.
                current = repo.get_rule(conn, rule_id)
                if current is None:
                    raise NotFound(f"규칙 {rule_id} 이 없다")
                raise DeletionConflict("활성 규칙은 삭제할 수 없습니다. 먼저 비활성화해 주세요.")
        except ForeignKeyViolation as exc:
            raise DeletionConflict("다른 기록에서 참조하는 규칙은 삭제할 수 없습니다.") from exc


def _check_page(page: int, size: int) -> None:
    if page < 1 or not 1 <= size <= MAX_PAGE_SIZE:
        raise InvalidQuery(f"page는 1 이상, size는 1~{MAX_PAGE_SIZE}여야 합니다.")


def _page(rows: list[dict[str, Any]], total: int, page: int, size: int) -> dict[str, Any]:
    """페이지 응답의 공통 형태. `total_pages` 는 결과가 없어도 1."""
    return {
        "items": rows,
        "total": total,
        "page": page,
        "size": size,
        "total_pages": max(1, (total + size - 1) // size),
    }


__all__ = [
    "ALLOWED_TRANSITIONS",
    "COMMENT_REQUIRED",
    "MAX_PAGE_SIZE",
    "STATUSES",
    "RuleService",
]
