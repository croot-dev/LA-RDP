"""의도된 실패 예외. `api/problem.py` 가 `status` · `code` 로 problem+json 응답 생성."""

from __future__ import annotations


class GovernanceError(Exception):
    """이 컴포넌트가 의도해서 내는 실패의 기반 클래스."""

    status = 400
    code = "invalid_request"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class DeletionConflict(GovernanceError):
    """`ACTIVE` 이거나 다른 행이 참조해 삭제 불가."""

    status = 409
    code = "deletion_conflict"


class NotFound(GovernanceError):
    """대상 없음."""

    status = 404
    code = "not_found"


class DuplicateTerm(GovernanceError):
    """`(domain_cd, term_nm)` 중복. 한 도메인에 같은 용어명이 둘이면 표준 판별 불가."""

    status = 409
    code = "duplicate_term"


class DuplicateExpression(GovernanceError):
    """`(term_id, expression)` 중복."""

    status = 409
    code = "duplicate_expression"


class UnknownCode(GovernanceError):
    """코드표에 없는 값. `domain_cd` · `expression_type` · `origin` 이 해당."""

    status = 400
    code = "unknown_code"


class InvalidStatus(GovernanceError):
    """상태 어휘 밖의 값 또는 허용되지 않는 전환."""

    status = 400
    code = "invalid_status"


class InvalidQuery(GovernanceError):
    """목록 조회 파라미터 오류. 페이지 크기 · 정렬 키 · 상태 값 등."""

    status = 400
    code = "invalid_query"


__all__ = [
    "DeletionConflict",
    "DuplicateExpression",
    "DuplicateTerm",
    "GovernanceError",
    "InvalidQuery",
    "InvalidStatus",
    "NotFound",
    "UnknownCode",
]
