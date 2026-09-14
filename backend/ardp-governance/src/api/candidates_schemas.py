"""후보 등록 API 의 요청 스키마.

응답은 `terms_schemas` 의 `TermDetail` · `ExpressionOut` 을 그대로 쓴다. 후보도
같은 표의 한 줄이라 모양이 다르지 않고, 별도 모델을 두면 같은 것을 두 이름으로
부르게 되기 때문.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field

#: 근거의 종류. `gov_ref_type` 코드표와 일치해야 한다. 값이 늘면 코드표에 INSERT
#: 한 줄이므로 여기서 Literal 로 묶지 않는다 — 코드표 확인은 서비스가 한다.
RefType = str


class EvidenceIn(BaseModel):
    """제안의 근거 한 줄입니다.

    `ref_id` 를 읽는 법은 `ref_type` 이 정합니다. `doc` 이면 완전한 URI 입니다
    (`s3://…`) — 조립해야 아는 위치는 과거 행이 어디였는지 잃기 때문입니다.
    """

    ref_type: RefType = Field(description="doc · block · section · page · chunk")
    ref_id: str = Field(min_length=1, description="그 종류에서 대상을 가리키는 식별자")
    ref_reason: str | None = Field(default=None, description="왜 이것이 근거가 되는가")
    #: 0.000~1.000. `numeric(4,3)` 이라 소수점 이하 세 자리까지 저장된다.
    ref_confidence: float | None = Field(default=None, ge=0, le=1)


class CandidateTermCreate(BaseModel):
    """후보 용어 등록 요청입니다.

    `status` 는 `CANDIDATE`, `origin` 은 `AGENT` 로 서버가 고정합니다. `source_ref`
    에는 `run_id` 가 들어갑니다 — 어느 추론에서 나온 제안인지 답해야 하기 때문입니다.
    """

    domain_cd: str
    term_nm: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    run_id: UUID = Field(description="이 제안을 낸 추론 run")
    #: 근거 없는 후보는 왜 제안됐는지 답할 수 없으므로 최소 한 건을 요구한다.
    evidence: list[EvidenceIn] = Field(min_length=1)


class CandidateExpressionCreate(BaseModel):
    """후보 변형표현 등록 요청입니다. 고정되는 값은 후보 용어와 같습니다."""

    expression: str = Field(min_length=1, max_length=200)
    expression_type: str
    run_id: UUID = Field(description="이 제안을 낸 추론 run")
    evidence: list[EvidenceIn] = Field(min_length=1)
