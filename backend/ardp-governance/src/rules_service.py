"""규칙의 관리 규칙. 질의는 `rules_repository` 가 수행한다.

규칙은 화면에서 만들지 않는다. 외부 모듈이 `CANDIDATE` 로 넣은 것을 검토해
상태를 바꾸거나 지우는 것이 이 서비스의 전부다. 그래서 생성·내용 수정 메서드가
없다. docs/design/0004-governance-rule-management.md 참조.
"""

from __future__ import annotations

from typing import Any

from psycopg.errors import ForeignKeyViolation, RaiseException
from psycopg_pool import ConnectionPool

from . import rules_repository as repo
from .db import reading, writing
from .domain_options import domain_options
from .errors import DeletionConflict, InvalidQuery, InvalidStatus, NotFound

MAX_PAGE_SIZE = 200

#: 상태 어휘. DB 의 `gov_rule_status_known` CHECK 와 일치해야 한다.
STATUSES = ("CANDIDATE", "ACTIVE", "INACTIVE", "REJECTED")

#: 현재 상태에서 갈 수 있는 다음 상태. `CANDIDATE` 로 돌아가는 전환이 어디에도
#: 없는 이유는 후보가 외부 모듈의 발견 결과이지 사용자가 만드는 상태가 아니기 때문.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "CANDIDATE": frozenset({"ACTIVE", "REJECTED"}),
    "ACTIVE": frozenset({"INACTIVE"}),
    "INACTIVE": frozenset({"ACTIVE"}),
    "REJECTED": frozenset({"ACTIVE"}),
}

#: 의견이 필수인 전환 대상. 반려와 비활성화는 기준을 쓰지 않기로 하는 판단이고,
#: 왜 껐는지가 없으면 다음 검토자가 같은 규칙을 다시 올린다.
COMMENT_REQUIRED = frozenset({"REJECTED", "INACTIVE"})


class RuleService:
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
        """목록 한 페이지를 조회한다. 정렬은 최신 수정순으로 고정이다.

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
        with reading(self._pool) as conn:
            rule = repo.get_rule(conn, rule_id)
        if rule is None:
            raise NotFound(f"규칙 {rule_id} 이 없다")
        return rule

    def evidences(self, rule_id: int, *, page: int = 1, size: int = 20) -> dict[str, Any]:
        """규칙의 발견 근거를 페이지 단위로 반환한다.

        Raises:
            InvalidQuery: `size` 가 범위를 벗어날 때.
            NotFound: 규칙이 없을 때.
        """
        _check_page(page, size)
        with reading(self._pool) as conn:
            if not repo.rule_exists(conn, rule_id):
                raise NotFound(f"규칙 {rule_id} 이 없다")
            rows, total = repo.evidences_of(conn, rule_id, limit=size, offset=(page - 1) * size)
        return _page(rows, total, page, size)

    def history(self, rule_id: int, *, page: int = 1, size: int = 20) -> dict[str, Any]:
        """규칙의 변경 이력을 최신순으로 반환한다.

        Raises:
            InvalidQuery: `size` 가 범위를 벗어날 때.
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
        """상태를 전환하고 검토 의견을 남긴다.

        같은 상태를 다시 요청하면 변경 없이 현재 값을 돌려준다. 검토 시각을 다시
        찍으면 아무 판단도 없었던 재요청이 이력에 검토로 남기 때문. 의견 필수
        검증은 그 경우에도 유지한다.

        허용 전환인지는 서버가 읽은 현재 상태로 판정한다. 요청이 기대 상태를
        실어 보내지 않으므로 화면이 본 값과 어긋나면 여기서 걸린다.

        Args:
            rule_id: 대상 규칙.
            status: 바꿀 상태. `ALLOWED_TRANSITIONS` 의 값이어야 한다.
            comment: 검토 의견. 반려·비활성화에서는 공백만으로 불가.

        Returns:
            변경 후의 규칙 상세.

        Raises:
            InvalidStatus: 상태 어휘 밖이거나 허용되지 않는 전환일 때, 또는
                의견이 필요한 전환에 내용이 없을 때.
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
            # The evidence constraint is deferred: failure can occur on context exit.
            if "agent_needs_evidence()" not in (exc.diag.context or ""):
                raise
            raise InvalidStatus(
                "발견 근거가 없는 AGENT 규칙은 상태를 변경할 수 없습니다. 근거를 확인해 주세요."
            ) from exc
        return self.get_rule(rule_id)

    def delete_rule(self, rule_id: int) -> None:
        """규칙과 연결된 근거를 함께 지운다.

        `ACTIVE` 는 지울 수 없다. 판정에 쓰이는 기준이 사라지면 그 기준으로 내려진
        과거 판정이 가리킬 곳을 잃기 때문. 비활성화는 별도 작업이라 여기서 자동으로
        수행하지 않는다.

        Raises:
            NotFound: 규칙이 없을 때.
            DeletionConflict: `ACTIVE` 이거나 다른 기록이 참조할 때.
        """
        try:
            with writing(self._pool) as conn:
                if repo.delete_rule(conn, rule_id):
                    return
                # 지우지 못한 이유가 부재인지 활성인지는 여기서만 갈린다.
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
    """페이지 응답의 공통 형태. `total_pages` 는 결과가 없어도 1이다."""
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
