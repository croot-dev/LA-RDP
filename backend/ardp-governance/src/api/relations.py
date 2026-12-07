"""관계 탐색 라우트(`GET /relations`). 도메인 · 표준용어 · 변형표현 · 규칙의 현재 참조 관계."""

from fastapi import APIRouter, Depends, Query, Request
from psycopg_pool import ConnectionPool

from .. import relations_repository
from ..db import reading
from .relations_schemas import RelationGraph
from .terms_schemas import Status

router = APIRouter(tags=["relations"])


def get_pool(request: Request) -> ConnectionPool:
    """lifespan 이 연 연결 풀."""
    return request.app.state.pool


@router.get("/relations", response_model=RelationGraph, summary="거버넌스 관계 탐색")
def get_relations(
    q: str = Query(default="", max_length=200),
    domain_cd: str = Query(default="", max_length=200),
    status_filter: list[Status] = Query(default=[], alias="status"),  # noqa: B008
    focus_id: str | None = Query(
        default=None,
        alias="focus",
        max_length=250,
        pattern=r"^(domain:.+|(?:term|expression|rule):[1-9][0-9]*)$",
    ),
    limit: int = Query(default=100, ge=1, le=500),
    pool: ConnectionPool = Depends(get_pool),  # noqa: B008
) -> RelationGraph:
    """실제 저장된 참조 관계만 반환합니다. 전체 관계망이나 정책 스냅샷은 아닙니다.

    - 기본 조회는 등록된 용어·표현·규칙에서 시작합니다.
    - 검토 대기(`CANDIDATE`) 객체는 승인 전 제안이므로 포함하지 않습니다.
      `focus`로 지정하면 404, `status=CANDIDATE`는 빈 결과입니다.
    - `q`는 이름·설명·식별자를 검색하고, `focus`는 해당 객체의 이웃을 탐색합니다.
      둘 다 전달하면 `focus`가 우선합니다. 없는 객체는 404입니다.
    - `domain_cd`는 하위 도메인까지, `status`는 반복해서 지정할 수 있습니다.
      필터는 검색 결과와 이웃에 적용합니다. 명시한 중심 객체와 상위 참조 객체는
      필터 밖이어도 연결 맥락을 위해 포함될 수 있습니다.
    - `limit`은 상위 객체를 포함한 노드 수의 상한입니다. `truncated=true`이면 검색이나
      연결 범위 일부가 생략되었으므로 중심 객체나 필터로 범위를 좁혀야 합니다.
    """
    with reading(pool) as conn:
        return RelationGraph(
            **relations_repository.relation_graph(
                conn,
                q=q.strip(),
                domain_cd=domain_cd,
                statuses=list(status_filter),
                focus_id=focus_id,
                limit=limit,
            )
        )
