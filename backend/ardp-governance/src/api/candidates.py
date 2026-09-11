"""Domain Agent 가 후보를 제안하는 라우트.

`/terms` 와 나누는 이유는 «만드는 것»이 다르기 때문이다. 그쪽은 레거시 조직
담당자가 화면에서 넣는 활성 항목(`ACTIVE` · `LEGACY`)이고, 여기는 기계가 문서에서
추론해 제안한 후보(`CANDIDATE` · `AGENT`)다. 한 경로에서 둘을 받으면 `status` 와
`origin` 을 요청이 정하게 되고, 그 순간 화면에서도 후보를 만들 수 있게 된다.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status

from ..service import TermService
from .candidates_schemas import CandidateExpressionCreate, CandidateTermCreate
from .terms_schemas import ExpressionOut, TermDetail

router = APIRouter(prefix="/candidates", tags=["candidates"])


def get_service(request: Request) -> TermService:
    """lifespan 이 연 풀로 서비스를 만든다."""
    return TermService(request.app.state.pool)


@router.post(
    "/terms",
    status_code=status.HTTP_201_CREATED,
    response_model=TermDetail,
    summary="후보 표준용어 제안",
)
def propose_term(
    payload: CandidateTermCreate,
    service: TermService = Depends(get_service),  # noqa: B008
) -> TermDetail:
    """발견한 표준용어를 후보로 등록합니다.

    등록된 용어는 `status=CANDIDATE` · `origin=AGENT` 이며 `source_ref` 에 `run_id`
    가 들어갑니다. 세 값 모두 서버가 정하므로 요청으로 바꿀 수 없습니다.

    근거(`evidence`)를 최소 한 건 받습니다. 근거가 없으면 왜 제안했는지 답할 수
    없기 때문입니다. 후보와 근거는 같은 트랜잭션에 기록됩니다.

    같은 도메인에 같은 용어명이 있으면 409, 모르는 도메인이나 근거 유형이면 400을
    반환합니다.
    """
    return TermDetail(
        **service.propose_term(
            domain_cd=payload.domain_cd,
            term_nm=payload.term_nm,
            description=payload.description,
            run_id=str(payload.run_id),
            evidence=[item.model_dump() for item in payload.evidence],
        )
    )


@router.post(
    "/terms/{term_id}/expressions",
    status_code=status.HTTP_201_CREATED,
    response_model=ExpressionOut,
    summary="후보 변형표현 제안",
)
def propose_expression(
    term_id: int,
    payload: CandidateExpressionCreate,
    service: TermService = Depends(get_service),  # noqa: B008
) -> ExpressionOut:
    """발견한 변형표현을 후보로 등록합니다.

    고정되는 값과 근거 요구는 후보 용어와 같습니다. 모르는 `term_id` 면 404, 같은
    용어에 같은 표현이 있으면 409를 반환합니다.
    """
    return ExpressionOut(
        **service.propose_expression(
            term_id,
            expression=payload.expression,
            expression_type=payload.expression_type,
            run_id=str(payload.run_id),
            evidence=[item.model_dump() for item in payload.evidence],
        )
    )
