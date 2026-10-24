"""용어·표현 라우트. 판단은 `service` 가 하고 여기서는 요청을 옮기기만 한다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response, status

from ..service import TermService
from .terms_schemas import (
    CodeOut,
    DomainOut,
    ExpressionCreate,
    ExpressionOut,
    ExpressionUpdate,
    StatusChange,
    TermCreate,
    TermDetail,
    TermHistoryPage,
    TermPage,
    TermUpdate,
)

router = APIRouter(tags=["terms"])


def get_service(request: Request) -> TermService:
    """lifespan 이 연 풀로 서비스를 만든다."""
    return TermService(request.app.state.pool)


@router.get("/terms", response_model=TermPage, summary="표준용어 목록 조회")
def list_terms(
    q: str = "",
    domain_cd: str = "",
    status_filter: list[str] = Query(default=[], alias="status"),  # noqa: B008
    sort: str = "updated_at",
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1),
    service: TermService = Depends(get_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> TermPage:
    """표준용어 목록을 페이지 단위로 조회합니다.

    - `q` 는 용어명·설명과 변형표현을 함께 검색합니다. 표현이 매칭되면 해당 표현이
      `matched_expressions` 에 담겨, 목록에서 매칭 근거를 확인할 수 있습니다.
    - `status` 는 반복해서 줄 수 있습니다. 검토 대기 목록은 `status=CANDIDATE` 입니다.
      생략하면 상태를 거르지 않습니다.
    - `sort` 는 `term_nm` · `domain_cd` · `updated_at` · `status` 를 받습니다.
    - `domain_cd`를 지정하면 해당 도메인과 저장된 `parent_cd` 관계의 하위 도메인에
      속한 용어까지 포함합니다. 생략하면 도메인을 거르지 않습니다.
    """
    return TermPage(
        **service.list_terms(
            q=q,
            domain_cd=domain_cd,
            statuses=status_filter,
            sort=sort,
            desc=order == "desc",
            page=page,
            size=size,
        )
    )


@router.post(
    "/terms",
    status_code=status.HTTP_201_CREATED,
    response_model=TermDetail,
    summary="표준용어 등록",
)
def create_term(
    payload: TermCreate,
    response: Response,
    service: TermService = Depends(get_service),  # noqa: B008
) -> TermDetail:
    """표준용어를 등록합니다.

    등록된 용어는 `origin=LEGACY` · `status=ACTIVE` 입니다. 같은 도메인에 같은
    용어명이 있으면 409를 반환합니다. 도메인이 다르면 같은 이름이라도 다른
    용어이므로 허용됩니다.
    """
    term = service.create_term(
        domain_cd=payload.domain_cd,
        term_nm=payload.term_nm,
        description=payload.description,
    )
    response.headers["Location"] = f"/terms/{term['term_id']}"
    return TermDetail(**term)


@router.get("/terms/{term_id}", response_model=TermDetail, summary="표준용어 상세 조회")
def get_term(
    term_id: int,
    service: TermService = Depends(get_service),  # noqa: B008
) -> TermDetail:
    """표준용어 하나와 그 변형표현 목록을 조회합니다."""
    return TermDetail(**service.get_term(term_id))


@router.patch("/terms/{term_id}", response_model=TermDetail, summary="표준용어 수정")
def update_term(
    term_id: int,
    payload: TermUpdate,
    service: TermService = Depends(get_service),  # noqa: B008
) -> TermDetail:
    """전달된 필드만 수정합니다.

    `domain_cd` 는 변경할 수 없습니다. 도메인이 용어 신원의 일부라 도메인 이동은
    다른 용어가 되는 것과 같기 때문입니다.
    """
    return TermDetail(**service.update_term(term_id, payload.model_dump()))


@router.post("/terms/{term_id}/status", response_model=TermDetail, summary="표준용어 상태 전환")
def change_term_status(
    term_id: int,
    payload: StatusChange,
    service: TermService = Depends(get_service),  # noqa: B008
) -> TermDetail:
    """상태를 전환합니다. `ACTIVE` · `INACTIVE` · `REJECTED` 중 하나입니다.

    용어를 보존하면서 사용 여부를 변경합니다. `CANDIDATE` 로는 전환할 수 없습니다. 후보는
    Domain Agent 가 발견 시 생성하는 상태입니다.
    """
    return TermDetail(**service.change_term_status(term_id, payload.status, payload.review_comment))


@router.post(
    "/terms/{term_id}/expressions",
    status_code=status.HTTP_201_CREATED,
    response_model=ExpressionOut,
    summary="변형표현 추가",
)
def add_expression(
    term_id: int,
    payload: ExpressionCreate,
    service: TermService = Depends(get_service),  # noqa: B008
) -> ExpressionOut:
    """표준용어에 변형표현을 추가합니다.

    같은 용어에 같은 표현이 있으면 409를 반환합니다.
    """
    return ExpressionOut(
        **service.add_expression(
            term_id,
            expression=payload.expression,
            expression_type=payload.expression_type,
            status=payload.status,
        )
    )


@router.patch("/expressions/{expression_id}", response_model=ExpressionOut, summary="변형표현 수정")
def update_expression(
    expression_id: int,
    payload: ExpressionUpdate,
    service: TermService = Depends(get_service),  # noqa: B008
) -> ExpressionOut:
    """전달된 필드만 수정합니다."""
    return ExpressionOut(**service.update_expression(expression_id, payload.model_dump()))


@router.post(
    "/expressions/{expression_id}/status",
    response_model=ExpressionOut,
    summary="변형표현 상태 전환",
)
def change_expression_status(
    expression_id: int,
    payload: StatusChange,
    service: TermService = Depends(get_service),  # noqa: B008
) -> ExpressionOut:
    """표현을 활성화하거나 비활성화합니다.

    오탐이 발생하는 표현의 비활성화 사유를 보존하려면 `INACTIVE` 로 둡니다.
    """
    return ExpressionOut(
        **service.change_expression_status(expression_id, payload.status, payload.review_comment)
    )


@router.delete("/terms/{term_id}", status_code=204, summary="표준용어 삭제")
def delete_term(
    term_id: int,
    service: TermService = Depends(get_service),  # noqa: B008
) -> Response:
    """표준용어와 소속 변형표현을 함께 삭제합니다.

    `ACTIVE` 용어는 삭제할 수 없습니다. 먼저 비활성화해야 하며, 직접 요청하면 409를
    반환합니다. 다른 용어나 규칙이 참조하는 경우도 409입니다. 없는 용어면 404입니다.
    """
    service.delete_term(term_id)
    return Response(status_code=204)


@router.delete("/expressions/{expression_id}", status_code=204, summary="변형표현 삭제")
def delete_expression(
    expression_id: int,
    service: TermService = Depends(get_service),  # noqa: B008
) -> Response:
    service.delete_expression(expression_id)
    return Response(status_code=204)


@router.get("/domains", response_model=list[DomainOut], summary="도메인 목록")
def list_domains(
    service: TermService = Depends(get_service),  # noqa: B008
) -> list[DomainOut]:
    """화면의 Domain 필터가 조회하는 코드표입니다. 사용 중인 도메인만 반환합니다."""
    return [DomainOut(**row) for row in service.domains()]


@router.get("/expression-types", response_model=list[CodeOut], summary="표현 유형 목록")
def list_expression_types(
    service: TermService = Depends(get_service),  # noqa: B008
) -> list[CodeOut]:
    """표현 등록 화면의 유형 드롭다운이 조회하는 코드표입니다."""
    return [CodeOut(**row) for row in service.expression_types()]


@router.get("/origins", response_model=list[CodeOut], summary="출처 목록")
def list_origins(
    service: TermService = Depends(get_service),  # noqa: B008
) -> list[CodeOut]:
    """목록의 출처 필터가 조회하는 코드표입니다."""
    return [CodeOut(**row) for row in service.origins()]


@router.get("/terms/{term_id}/history", response_model=TermHistoryPage, summary="용어 변경 이력")
def term_history(
    term_id: int,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    expression_id: int | None = Query(default=None, ge=1),
    service: TermService = Depends(get_service),  # noqa: B008
) -> TermHistoryPage:
    """용어와 소속 표현의 이력을 최신순으로 조회한다. 삭제된 표현도 포함한다."""
    return TermHistoryPage(
        **service.term_history(
            term_id,
            page=page,
            size=size,
            expression_id=expression_id,
        )
    )
