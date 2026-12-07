"""용어·표현 API 의 요청·응답 스키마.

필드 이름은 DB 컬럼명을 그대로 사용. 화면·API·DB 표기가 갈리면 이름이 바뀐 단계를
추적하는 비용이 계속 발생하기 때문.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

#: 상태 어휘. DB 의 `*_status_known` CHECK 와 일치 필요.
Status = Literal["CANDIDATE", "ACTIVE", "INACTIVE", "REJECTED"]

#: 출처. 004 가 재정의한 값이며 `gov_origin` 코드표와 일치 필요.
#: `AGENT` 는 Domain Agent, `EXPERT` 는 패치 적용 경로가 생성.
Origin = Literal["AGENT", "EXPERT", "LEGACY"]


class ExpressionOut(BaseModel):
    """변형표현 한 줄입니다."""

    expression_id: int
    term_id: int
    expression: str
    expression_type: str
    status: Status
    origin: Origin


class ExpressionCreate(BaseModel):
    """표현 등록 요청입니다. 출처는 LEGACY, 기본 상태는 ACTIVE입니다."""

    expression: str = Field(min_length=1, max_length=200)
    expression_type: str
    status: Literal["ACTIVE", "INACTIVE", "REJECTED"] = "ACTIVE"


class ExpressionUpdate(BaseModel):
    """표현 수정 요청입니다. 전달된 필드만 반영됩니다."""

    expression: str | None = Field(default=None, min_length=1, max_length=200)
    expression_type: str | None = None


class TermOut(BaseModel):
    """목록 한 줄입니다."""

    term_id: int
    domain_cd: str
    term_nm: str
    description: str
    status: Status
    origin: Origin
    expression_count: int
    updated_at: datetime
    updated_by: str

    #: 검색어에 매칭된 표현입니다. `q` 로 검색했을 때만 채워지며, 표현으로 찾은 결과의
    #: 매칭 근거를 목록에 표시하는 데 씁니다.
    matched_expressions: list[str] = Field(default_factory=list)


class TermDetail(TermOut):
    """상세입니다. 목록 필드에 표현 목록이 추가됩니다."""

    expressions: list[ExpressionOut] = Field(default_factory=list)
    review_comment: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None


class TermCreate(BaseModel):
    """용어 등록 요청입니다.

    `status` 와 `origin` 은 받지 않습니다. 서버가 `ACTIVE` · `LEGACY` 로 정하며,
    `CANDIDATE` 는 Domain Agent 가 생성합니다.
    """

    domain_cd: str
    term_nm: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)


class TermUpdate(BaseModel):
    """용어 수정 요청입니다. 전달된 필드만 반영됩니다.

    `domain_cd` 는 변경 불가. `(domain_cd, term_nm)` 이 유일 제약이라 도메인이
    용어 신원의 일부이며, 도메인 이동은 다른 용어가 되는 것과 같기 때문.
    """

    term_nm: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1)


class StatusChange(BaseModel):
    """상태 전환 요청입니다."""

    status: Status
    #: 검토 의견입니다. 필수는 아니지만 `REJECTED` 전환 시 사유를 남기는 것이 좋습니다.
    review_comment: str | None = None


class TermPage(BaseModel):
    """목록 한 페이지입니다."""

    items: list[TermOut]
    domain_cds: list[str] = Field(
        default_factory=list,
        description="후보 제외 용어가 있는 도메인과 상위 도메인. 필터·페이지와 무관",
    )
    total: int
    page: int
    size: int


class CodeOut(BaseModel):
    """코드표 한 줄입니다. 화면의 드롭다운이 조회합니다."""

    code: str
    description: str


class DomainOut(CodeOut):
    """도메인입니다. 표시용 이름을 별도로 갖습니다."""

    name: str
    parent_cd: str | None = Field(
        description="코드 규칙으로 계산한 상위 도메인 코드(예: IND-A). 최상위는 null입니다."
    )


class TermChangeOut(BaseModel):
    """용어 또는 표현의 변경 이력 한 건이다."""

    change_id: int
    table_nm: str
    row_pk: str
    action: Literal["INSERT", "UPDATE", "DELETE"]
    changed_columns: list[str] | None = None
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    changed_by: str
    changed_at: datetime


class TermHistoryPage(BaseModel):
    """삭제된 표현을 포함하는 용어 변경 이력 페이지다."""

    items: list[TermChangeOut]
    total: int
    page: int
    size: int
    total_pages: int
