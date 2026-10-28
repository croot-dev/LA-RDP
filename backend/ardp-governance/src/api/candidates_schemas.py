"""후보 제안 묶음의 HTTP 처리 결과. 요청은 proposals.ProposalBatch를 그대로 사용한다."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from ..proposal_import import Outcome
from .terms_schemas import Status

CandidateType = Literal["TERM", "EXPRESSION", "RULE"]


class CandidateOut(BaseModel):
    """Domain Agent 제안과 검토 결과. 신원은 유형과 subject_id의 조합이다."""

    candidate_type: CandidateType
    subject_id: int
    domain_cd: str
    job_ids: list[str]
    discovered_text: str
    proposal_detail: str | None
    target_term_id: int | None
    target_term_nm: str | None
    target_term_status: Status | None
    status: Status
    evidence_count: int
    confidence: float | None
    proposed_at: datetime | None = Field(description="최초 INSERT 이력 시각. 이력이 없으면 null")
    updated_at: datetime
    review_comment: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None


class CandidatePage(BaseModel):
    items: list[CandidateOut]
    total: int
    page: int
    size: int
    total_pages: int
    counts: dict[Status, int]
    job_ids: list[str] = Field(
        description="모든 AGENT 후보의 Job 선택지. 필터·페이지와 무관한 내림차순"
    )
    domain_cds: list[str] = Field(description="모든 AGENT 후보의 도메인 선택지. 필터·페이지와 무관")


class CandidateEvidence(BaseModel):
    evidence_id: int
    job_id: str | None
    run_id: UUID | None
    ref_type: str
    ref_id: str
    ref_reason: str | None
    ref_confidence: float | None


class CandidateDetail(CandidateOut):
    description: str | None
    expression_type: str | None
    rule_policy: str | None
    rule_type: str | None
    pattern: str | None
    evidences: list[CandidateEvidence]
    evidence_page: int


class CandidateImportReport(BaseModel):
    """전체 반영 여부와 항목별 결과. 거부·dry-run이면 created 항목도 저장되지 않는다."""

    batch_id: str
    applied: bool
    dry_run: bool
    warnings: list[str]
    outcomes: list[Outcome]
    counts: dict[str, dict[str, int]]
