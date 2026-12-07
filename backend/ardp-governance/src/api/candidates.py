"""후보(AGENT 제안) 검토 목록 · 상세 조회와 제안 묶음 등록 라우트."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from psycopg_pool import ConnectionPool

from .. import candidate_queries, proposal_import
from ..db import reading
from ..proposals import ProposalBatch
from .candidates_schemas import CandidateDetail, CandidateImportReport, CandidatePage, CandidateType
from .terms_schemas import Status

router = APIRouter(tags=["candidates"])


def get_pool(request: Request) -> ConnectionPool:
    """lifespan 이 연 연결 풀."""
    return request.app.state.pool


@router.get("/candidates", response_model=CandidatePage, summary="후보 검토 목록")
def list_candidates(
    status_filter: Status = Query(default="CANDIDATE", alias="status"),  # noqa: B008
    candidate_type: CandidateType | None = None,
    domain_cd: str = "",
    job_id: int | None = Query(
        default=None, ge=1, description="발견 근거의 S3 경로에 기록된 Job ID"
    ),
    q: str = "",
    page: int = Query(default=1, ge=1),
    size: int = Query(default=10, ge=1, le=200),
    pool: ConnectionPool = Depends(get_pool),  # noqa: B008
) -> CandidatePage:
    """AGENT 제안을 통합 조회한다. 상태별 건수는 같은 유형·검색·도메인 조건으로 집계한다."""
    with reading(pool) as conn:
        return CandidatePage(
            **candidate_queries.list_candidates(
                conn,
                status=status_filter,
                candidate_type=candidate_type,
                domain_cd=domain_cd,
                job_id=job_id,
                q=q,
                page=page,
                size=size,
            )
        )


@router.get(
    "/candidates/{candidate_type}/{subject_id}",
    response_model=CandidateDetail,
    summary="후보 상세와 발견 근거",
)
def get_candidate(
    candidate_type: CandidateType,
    subject_id: int = Path(ge=1),
    evidence_page: int = Query(default=1, ge=1),
    pool: ConnectionPool = Depends(get_pool),  # noqa: B008
) -> CandidateDetail:
    """발견 근거를 5건씩 반환한다. 승인·반려는 기존 유형별 상태 전환 API를 사용한다."""
    with reading(pool) as conn:
        return CandidateDetail(
            **candidate_queries.get_candidate(
                conn,
                candidate_type,
                subject_id,
                evidence_page=evidence_page,
            )
        )


@router.post(
    "/candidates",
    response_model=CandidateImportReport,
    responses={400: {"model": CandidateImportReport, "description": "항목 거부로 전체 롤백"}},
    summary="후보 제안 묶음 등록",
)
def propose_candidates(
    payload: ProposalBatch,
    response: Response,
    dry_run: bool = Query(default=False, description="검증 후 롤백하고 결과만 반환"),
    pool: ConnectionPool = Depends(get_pool),  # noqa: B008
) -> CandidateImportReport:
    """terms·expressions·rules를 포함한 제안 JSON 전체를 한 번에 처리합니다.

    - 모든 신규 항목은 CANDIDATE·AGENT이며 batch_id가 source_ref와 근거의 run_id입니다.
    - 같은 묶음의 새 용어는 key로 참조합니다. 이미 있는 항목은 skipped로 처리합니다.
    - 거부가 하나라도 있으면 전체 롤백하고 HTTP 400과 항목별 사유를 반환합니다.
    - 성공과 dry_run은 HTTP 200입니다. applied=false이면 created 결과도 저장되지 않습니다.
    - 요청 형식·근거·묶음 내부 참조 검증 실패는 HTTP 422입니다.
    """
    # apply가 트랜잭션을 소유하므로 writing()이나 conn.transaction()으로 감싸지 않는다.
    with pool.connection() as conn:
        report = proposal_import.apply(
            conn, payload, actor=f"agent:{payload.proposed_by}", dry_run=dry_run
        )
    if report.rejected:
        response.status_code = status.HTTP_400_BAD_REQUEST
    return CandidateImportReport(**asdict(report), counts=report.counts(), dry_run=dry_run)
