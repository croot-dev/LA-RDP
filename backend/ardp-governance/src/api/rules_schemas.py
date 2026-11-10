"""규칙 API 의 요청·응답 스키마.

필드 이름은 DB 컬럼명을 그대로 쓴다. 화면·API·DB 표기가 갈리면 이름이 바뀐 단계를
추적하는 비용이 계속 발생하기 때문.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

#: 상태 어휘. DB 의 `gov_rule_status_known` CHECK 와 일치해야 한다.
Status = Literal["CANDIDATE", "ACTIVE", "INACTIVE", "REJECTED"]

#: 출처. 004 가 재정의한 값이며 `gov_origin` 코드표와 일치해야 한다.
Origin = Literal["AGENT", "EXPERT", "LEGACY"]


class RuleOut(BaseModel):
    """목록 한 줄입니다.

    대상 용어의 이름과 상태를 함께 담습니다. 행마다 용어를 다시 조회하지 않기
    위해서입니다.
    """

    rule_id: int
    domain_cd: str
    rule_nm: str
    description: str
    rule_policy: str
    rule_type: str

    #: 검사식. 읽는 법은 `rule_type` 이 정합니다. `REQUIRED` 처럼 없는 유형도 있습니다.
    pattern: str | None = None

    term_id: int
    term_nm: str

    #: 대상 용어의 상태. 규칙과 용어가 모두 ACTIVE 일 때만 판정에 쓰입니다.
    term_status: Status

    status: Status
    origin: Origin
    updated_at: datetime
    updated_by: str


class RuleDetail(RuleOut):
    """상세입니다. 목록 필드에 출처 지목과 검토 정보가 추가됩니다."""

    #: 그 집단의 어느 산출물인가. AGENT 면 run_id, EXPERT 면 패치 버전.
    source_ref: str | None = None

    review_comment: str | None = None
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None


class RuleStatusChange(BaseModel):
    """상태 전환 요청입니다.

    `REJECTED` 와 `INACTIVE` 로 바꿀 때는 `review_comment` 가 필수이며 공백만 있는
    값은 거부됩니다. 전환 가능 여부는 서버가 읽은 현재 상태로 판정합니다.
    """

    status: Status
    review_comment: str | None = None


class RuleEvidenceOut(BaseModel):
    """발견 근거 한 건입니다. 왜 이 규칙이 제안됐는지의 답입니다."""

    evidence_id: int
    rule_id: int

    #: 이 근거를 낸 실행. 사람이 등록한 규칙에는 없습니다.
    run_id: UUID | None = None

    #: 근거의 종류와 그 종류 안의 신원. 읽는 법을 `ref_type` 이 정합니다.
    ref_type: str
    ref_id: str

    ref_reason: str | None = None

    #: 확신도. 0.000~1.000 범위의 소수입니다.
    ref_confidence: float | None = None

    updated_at: datetime
    updated_by: str


class RuleChangeOut(BaseModel):
    """규칙의 변경 이력 한 건입니다. DB 트리거가 남긴 기록입니다."""

    change_id: int
    table_nm: str
    row_pk: str
    action: Literal["INSERT", "UPDATE", "DELETE"]
    changed_columns: list[str] | None = None
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    changed_by: str
    changed_at: datetime


class _Page(BaseModel):
    """페이지 응답의 공통 필드입니다."""

    total: int
    page: int
    size: int
    total_pages: int


class RulePage(_Page):
    """목록 한 페이지입니다."""

    items: list[RuleOut] = Field(default_factory=list)
    domain_cds: list[str] = Field(
        default_factory=list,
        description="후보 제외 규칙이 있는 도메인과 상위 도메인. 필터·페이지와 무관",
    )


class RuleEvidencePage(_Page):
    """발견 근거 한 페이지입니다."""

    items: list[RuleEvidenceOut] = Field(default_factory=list)


class RuleHistoryPage(_Page):
    """변경 이력 한 페이지입니다."""

    items: list[RuleChangeOut] = Field(default_factory=list)


class CodeOut(BaseModel):
    """코드표 한 줄입니다. 화면의 드롭다운이 조회합니다."""

    code: str
    description: str
