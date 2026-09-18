"""커넥션 API. HTTP 요청을 서비스 호출로 옮기는 일만 하고, 규칙은 여기 두지 않는다."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response, status

from src.api.deps import get_connection_service, get_settings_dep
from src.config import Settings
from src.errors import InvalidQuery
from src.schemas import (
    ConnectionCreate,
    ConnectionOut,
    ConnectionPage,
    ConnectionUpdate,
    ProbeOut,
    ProbeRequest,
    SavedProbeRequest,
)
from src.services.connections import ConnectionService

router = APIRouter(prefix="/connections", tags=["connections"])


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ConnectionOut,
    summary="커넥션 등록",
)
async def create_connection(
    payload: ConnectionCreate,
    response: Response,
    service: ConnectionService = Depends(get_connection_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ConnectionOut:
    """새 커넥션을 등록합니다.

    `config` 의 접속 정보는 `connection_type` 에 맞는 스키마로 검증됩니다.
    `secret` 은 이후 어떤 응답에도 그대로 노출되지 않습니다.

    `direction_type` 은 `source` 또는 `destination` 입니다. 등록 시점에 그 방향으로
    실제 접속해서 권한까지 확인하고, 확인하지 못하면 저장하지 않고 422를
    반환합니다. 유형이 그 방향을 아예 지원하지 않으면(예: `postgres` 에
    `destination`) 400입니다. 저장하기 전에 값만 시험하려면
    `POST /connections/test` 를 먼저 호출하세요.

    같은 이름의 커넥션이 이미 있으면 409를 반환합니다.
    """
    connection = await service.create(
        name=payload.name,
        connection_type=payload.connection_type,
        direction_type=payload.direction_type,
        config=payload.config,
        secret=payload.secret,
        description=payload.description,
    )
    response.headers["Location"] = f"/connections/{connection.connection_id}"
    return ConnectionOut.of(connection, service.info_of(connection))


@router.get("", response_model=ConnectionPage, summary="커넥션 목록 조회")
async def list_connections(
    q: str = "",
    connection_type: str = "",
    direction_type: str = "",
    status_filter: str = Query(default="", alias="status"),
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    service: ConnectionService = Depends(get_connection_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ConnectionPage:
    """등록된 커넥션 목록을 페이지 단위로 조회합니다. 최신 등록 순으로 정렬됩니다.

    - `q` 로 이름과 접속 정보를 검색합니다. 비밀번호는 검색 대상이 아닙니다.
    - `connection_type` 과 `direction_type`, `status` 로 결과를 좁힐 수 있습니다.
    - `page` 와 `size` 는 공통 페이지네이션 규칙을 따릅니다.
    """
    resolved_size = size or settings.page_size_default
    if resolved_size > settings.page_size_max:
        # RFC 9457 형식으로 반환해야 한다. 이 경로만 응답 모양이 다르면
        # 화면이 오류 처리 분기를 두 벌 갖게 된다.
        raise InvalidQuery(f"size 는 최대 {settings.page_size_max} 다: {resolved_size}")

    found = await service.list_page(
        q=q,
        connection_type=connection_type,
        direction_type=direction_type,
        status=status_filter,
        page=page,
        size=resolved_size,
    )
    return ConnectionPage(
        items=[ConnectionOut.of(c, service.info_of(c)) for c in found.items],
        page=found.page,
        size=found.size,
        total=found.total,
        total_pages=found.total_pages,
    )


# 리터럴 경로를 파라미터 경로보다 먼저 선언한다. 나중에 POST /connections/{connection_id} 가
# 생겨도 test 가 id 로 먹히지 않는다.
@router.post("/test", response_model=ProbeOut, summary="커넥션 설정 테스트")
async def test_connection_config(
    payload: ProbeRequest,
    service: ConnectionService = Depends(get_connection_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ProbeOut:
    """아직 저장하지 않은 접속 정보로 연결을 시도하고 결과를 반환합니다.

    커넥션을 등록하기 전에 입력한 값이 실제로 연결되는지 미리 확인할 때
    사용합니다. 연결에 실패해도 200을 반환합니다. 연결을 시도해서 그 결과가
    "연결 안 됨"으로 나온 것이지 요청 자체가 실패한 것이 아니기 때문입니다.
    성공 여부는 응답의 `connected` 필드로 판단하세요.

    이 API 는 아무것도 저장하지 않습니다. 이미 등록된 커넥션을 테스트하려면
    `POST /connections/{connection_id}/test` 를 사용하세요.
    """
    result, latency_ms = await service.probe_config(
        connection_type=payload.connection_type,
        direction_type=payload.direction_type,
        config=payload.config,
        secret=payload.secret,
        path=payload.path,
    )
    return ProbeOut(
        connected=result.connected,
        code=str(result.code),
        latency_ms=latency_ms,
        checked_at=datetime.now(UTC),
        detail=result.detail,
        path_checked=result.path_checked,
    )


@router.post("/{connection_id}/test", response_model=ProbeOut, summary="저장된 커넥션 테스트")
async def test_saved_connection(
    connection_id: int,
    payload: SavedProbeRequest | None = None,
    service: ConnectionService = Depends(get_connection_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ProbeOut:
    """저장된 커넥션의 접속 정보로 실제 연결을 시도하고 결과를 반환합니다.

    연결에 실패해도 200 을 반환합니다. "연결해 봤더니 안 되더라"는 정상적인
    검사 결과이지 서버 오류가 아니기 때문입니다. 성공 여부는 응답 본문의
    `connected` 필드로 판단하세요.

    검사 결과는 커넥션에 기록되어 목록의 연결 상태 표시에 반영됩니다.

    - `path` 를 지정하면 접속뿐 아니라 해당 경로 접근 가능 여부까지 확인합니다.
    - 응답의 `latency_ms` 는 원천에 접속하는 데 걸린 시간입니다.
    """
    result, latency_ms, _ = await service.probe_saved(
        connection_id, path=payload.path if payload else None
    )
    return ProbeOut(
        connected=result.connected,
        code=str(result.code),
        latency_ms=latency_ms,
        checked_at=datetime.now(UTC),
        detail=result.detail,
        path_checked=result.path_checked,
    )


@router.get("/{connection_id}", response_model=ConnectionOut, summary="커넥션 단건 조회")
async def get_connection(
    connection_id: int,
    service: ConnectionService = Depends(get_connection_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ConnectionOut:
    """커넥션 하나의 상세 정보를 조회합니다.

    존재하지 않는 `connection_id` 를 요청하면 404를 반환합니다.
    """
    connection = await service.get(connection_id)
    return ConnectionOut.of(connection, service.info_of(connection))


@router.patch("/{connection_id}", response_model=ConnectionOut, summary="커넥션 수정")
async def update_connection(
    connection_id: int,
    payload: ConnectionUpdate,
    service: ConnectionService = Depends(get_connection_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ConnectionOut:
    """커넥션의 설정을 수정합니다.

    `name`, `config`, `secret`, `description` 모두 선택 항목이며 보낸
    필드만 반영됩니다. `secret` 을 아예 보내지 않으면 기존 값을 그대로
    유지합니다.

    `config` 를 보내면 커넥션 유형에 맞는 스키마로 다시 검증합니다.

    `config` 나 `secret` 을 보내면 저장하기 전에 등록 때와 같은 방법으로 실제
    접속과 권한을 확인하고, 확인하지 못하면 아무것도 바꾸지 않고 422를
    반환합니다. `name` 과 `description` 만 보내면 원천에 접속하지 않습니다.
    원천이 죽어 있는 동안에도 이름은 고칠 수 있어야 하기 때문입니다.

    존재하지 않는 `connection_id` 를 요청하면 404를 반환합니다.
    """
    connection = await service.update(
        connection_id,
        name=payload.name,
        config=payload.config,
        secret=payload.secret,
        description=payload.description,
        # 값을 보내지 않은 것과 null 로 보낸 것은 다른 사건이다.
        secret_given="secret" in payload.model_fields_set,
    )
    return ConnectionOut.of(connection, service.info_of(connection))


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT, summary="커넥션 삭제")
async def delete_connection(
    connection_id: int,
    service: ConnectionService = Depends(get_connection_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> None:
    """커넥션을 삭제합니다.

    soft delete가 아니라 실제로 행을 지웁니다. 해당 커넥션에 속한 스캔과
    스캔 항목도 함께 삭제됩니다. 존재하지 않는 `connection_id` 를 요청하면
    404를 반환합니다.
    """
    await service.delete(connection_id)
