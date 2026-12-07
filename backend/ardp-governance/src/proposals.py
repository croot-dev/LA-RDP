"""Domain Agent 제안 묶음(`ardp.governance.proposals/1`)의 형식과 파일 내부 검증.

용어 · 표현 · 규칙과 각각의 근거는 한 추론의 산출물이라 한 문서로 받음. 번호가 없는
새 용어는 파일 안의 `key` 로 참조. 형식 정본은 `contracts/governance-policy-exchange.md` §2.

DB 를 봐야 아는 검증(코드표 · 중복 · 존재)은 `proposal_import.py` 담당. 여기서는
파일만으로 판단 가능한 것만 확인.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field, model_validator

#: 문서 형식의 이름과 판. 키를 빼거나 의미를 바꾸면 판 번호를 올려야 함.
FORMAT = "ardp.governance.proposals/1"


#: 근거의 종류. `gov_ref_type` 코드표와 일치 필요. 값 추가는 코드표 INSERT 한 줄이라
#: Literal 로 고정하지 않음. 코드표 확인은 `proposal_import` 담당.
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


class TermRef(BaseModel):
    """용어를 가리키는 값. 이미 있는 용어는 `term_id`, 이 파일의 새 용어는 `key`."""

    term_id: int | None = None
    key: str | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> TermRef:
        if (self.term_id is None) == (self.key is None):
            raise ValueError("term_id 와 key 중 정확히 하나가 필요")
        return self


class TermProposal(BaseModel):
    """후보 표준용어 한 건."""

    key: str = Field(min_length=1, description="이 파일 안에서 이 용어를 가리키는 이름")
    domain_cd: str
    term_nm: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    parent: TermRef | None = None
    evidence: list[EvidenceIn] = Field(min_length=1)


class ExpressionProposal(BaseModel):
    """후보 변형표현 한 건."""

    term: TermRef
    expression: str = Field(min_length=1, max_length=200)
    expression_type: str
    evidence: list[EvidenceIn] = Field(min_length=1)


class RuleProposal(BaseModel):
    """후보 규칙 한 건. 대상 용어가 없는 규칙은 표가 받지 않음 (`term_id NOT NULL`)."""

    term: TermRef
    domain_cd: str
    rule_nm: str = Field(min_length=1)
    rule_policy: str
    rule_type: str
    pattern: str | None = None
    description: str = Field(min_length=1)
    evidence: list[EvidenceIn] = Field(min_length=1)


class ProposalBatch(BaseModel):
    """제안 묶음 하나.

    `batch_id` 는 근거의 `run_id` 와 후보의 `source_ref` 로 저장된다. 파이프라인 밖에서
    만든 묶음에는 실행이 없으므로 묶음 번호가 그 자리를 대신함.
    """

    format: str
    batch_id: UUID
    base_policy_version: str | None = None
    proposed_by: str = Field(min_length=1)
    terms: list[TermProposal] = Field(default_factory=list)
    expressions: list[ExpressionProposal] = Field(default_factory=list)
    rules: list[RuleProposal] = Field(default_factory=list)

    @model_validator(mode="after")
    def _closed_in_file(self) -> ProposalBatch:
        if self.format != FORMAT:
            raise ValueError(f"format 은 {FORMAT!r} 이어야 함: {self.format!r}")
        keys = [t.key for t in self.terms]
        duplicated = sorted({k for k in keys if keys.count(k) > 1})
        if duplicated:
            raise ValueError(f"같은 key 가 둘 이상: {duplicated}")
        known = set(keys)
        refs = [t.parent for t in self.terms if t.parent] + [
            item.term for item in [*self.expressions, *self.rules]
        ]
        missing = sorted({r.key for r in refs if r.key is not None and r.key not in known})
        if missing:
            raise ValueError(f"terms 에 없는 key 를 가리킴: {missing}")
        return self


__all__ = [
    "FORMAT",
    "EvidenceIn",
    "ExpressionProposal",
    "ProposalBatch",
    "RuleProposal",
    "TermProposal",
    "TermRef",
]
