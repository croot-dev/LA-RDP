"""규칙 라우트. 판단은 `rules_service` 가 하고 여기서는 요청을 옮기기만 한다.

생성 POST 와 내용 수정 PATCH 가 없다. 규칙은 외부 모듈이 `CANDIDATE` 로 넣고
화면은 그것을 검토하기만 한다 — docs/design/0004-governance-rule-management.md.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, Response

from ..rules_service import RuleService
from .rules_schemas import (
    CodeOut,
    RuleDetail,
    RuleEvidencePage,
    RuleHistoryPage,
    RulePage,
    RuleStatusChange,
)

router = APIRouter(tags=["rules"])


def get_service(request: Request) -> RuleService:
    """lifespan 이 연 풀로 서비스를 만든다."""
    return RuleService(request.app.state.pool)


@router.get("/rules", response_model=RulePage, summary="규칙 목록 조회")
def list_rules(
    q: str = "",
    domain_cd: str = "",
    rule_policy: str = "",
    rule_type: str = "",
    status_filter: list[str] = Query(default=[], alias="status"),  # noqa: B008
    term_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    service: RuleService = Depends(get_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> RulePage:
    """규칙 목록을 페이지 단위로 조회합니다.

    - `q` 는 규칙명·설명과 대상 용어명을 함께 검색합니다.
    - `status` 는 반복해서 줄 수 있습니다. 검토 대기 목록은 `status=CANDIDATE` 입니다.
      생략하면 상태를 거르지 않습니다.
    - 정렬은 최근 수정순으로 고정이며 바꿀 수 없습니다.
    - 대상 용어의 이름과 상태가 각 행에 함께 담깁니다.
    - `domain_cd`를 지정하면 해당 도메인과 저장된 `parent_cd` 관계의 하위 도메인에
      속한 규칙까지 포함합니다. 생략하면 도메인을 거르지 않습니다.
    """
    return RulePage(
        **service.list_rules(
            q=q,
            domain_cd=domain_cd,
            rule_policy=rule_policy,
            rule_type=rule_type,
            statuses=status_filter,
            term_id=term_id,
            page=page,
            size=size,
        )
    )


@router.get("/rules/{rule_id}", response_model=RuleDetail, summary="규칙 상세 조회")
def get_rule(
    rule_id: int,
    service: RuleService = Depends(get_service),  # noqa: B008
) -> RuleDetail:
    """규칙 하나와 대상 용어 정보를 조회합니다.

    발견 근거와 변경 이력은 담기지 않습니다. 각각 `/rules/{rule_id}/evidences` 와
    `/rules/{rule_id}/history` 로 조회합니다. 없는 규칙이면 404를 반환합니다.
    """
    return RuleDetail(**service.get_rule(rule_id))


@router.post("/rules/{rule_id}/status", response_model=RuleDetail, summary="규칙 상태 전환")
def change_rule_status(
    rule_id: int,
    payload: RuleStatusChange,
    service: RuleService = Depends(get_service),  # noqa: B008
) -> RuleDetail:
    """상태를 전환하고 검토 의견을 저장합니다.

    허용되는 전환은 승인(`CANDIDATE`→`ACTIVE`), 반려(`CANDIDATE`→`REJECTED`),
    비활성화(`ACTIVE`→`INACTIVE`), 활성화(`INACTIVE`→`ACTIVE`),
    재승인(`REJECTED`→`ACTIVE`) 입니다. `CANDIDATE` 로는 되돌릴 수 없습니다.

    반려와 비활성화는 `review_comment` 가 필수이며 공백만 있는 값은 400을
    반환합니다. 그 밖의 허용되지 않는 전환도 400입니다.

    이미 그 상태면 아무것도 바꾸지 않고 현재 값을 반환합니다. 검토자와 검토 시각은
    서버가 기록합니다. 없는 규칙이면 404를 반환합니다.
    """
    return RuleDetail(**service.change_status(rule_id, payload.status, payload.review_comment))


@router.delete("/rules/{rule_id}", status_code=204, summary="규칙 삭제")
def delete_rule(
    rule_id: int,
    service: RuleService = Depends(get_service),  # noqa: B008
) -> Response:
    """규칙과 연결된 발견 근거를 함께 삭제합니다.

    `ACTIVE` 규칙은 삭제할 수 없습니다. 먼저 비활성화해야 하며, 직접 요청하면 409를
    반환합니다. 다른 기록이 참조하는 경우도 409입니다. 없는 규칙이면 404입니다.
    """
    service.delete_rule(rule_id)
    return Response(status_code=204)


@router.get(
    "/rules/{rule_id}/evidences", response_model=RuleEvidencePage, summary="규칙 발견 근거 조회"
)
def rule_evidences(
    rule_id: int,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    service: RuleService = Depends(get_service),  # noqa: B008
) -> RuleEvidencePage:
    """왜 이 규칙이 제안됐는지의 근거를 조회합니다.

    `AGENT` 출처 규칙에는 근거가 붙습니다. 사람이 등록한 규칙은 빈 목록입니다.
    """
    return RuleEvidencePage(**service.evidences(rule_id, page=page, size=size))


@router.get("/rules/{rule_id}/history", response_model=RuleHistoryPage, summary="규칙 변경 이력")
def rule_history(
    rule_id: int,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
    service: RuleService = Depends(get_service),  # noqa: B008
) -> RuleHistoryPage:
    """규칙의 변경 이력을 최신순으로 조회합니다.

    규칙 마스터의 변경만 담습니다. 발견 근거의 변경은 합치지 않습니다.
    """
    return RuleHistoryPage(**service.history(rule_id, page=page, size=size))


@router.get("/rule-policies", response_model=list[CodeOut], summary="규칙 정책 분류 목록")
def list_rule_policies(
    service: RuleService = Depends(get_service),  # noqa: B008
) -> list[CodeOut]:
    """목록의 정책 분류 필터가 조회하는 코드표입니다."""
    return [CodeOut(**row) for row in service.rule_policies()]


@router.get("/rule-types", response_model=list[CodeOut], summary="규칙 유형 목록")
def list_rule_types(
    service: RuleService = Depends(get_service),  # noqa: B008
) -> list[CodeOut]:
    """목록의 유형 필터가 조회하는 코드표입니다.

    `pattern` 을 읽는 법을 이 값이 정합니다.
    """
    return [CodeOut(**row) for row in service.rule_types()]
