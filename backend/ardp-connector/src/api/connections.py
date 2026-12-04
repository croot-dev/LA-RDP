"""커넥션 API 라우트를 정의한다. 요청을 `ConnectionService` 호출로 옮기고 규칙은 서비스에 둔다."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query, Response, status

from src.api.deps import get_connection_service, get_settings_dep
from src.config import Settings
from src.drivers.registry import get_driver
from src.errors import InvalidQuery
from src.schemas import (
    ConnectionCreate,
    ConnectionOut,
    ConnectionPage,
    ConnectionUpdate,
    OptionList,
    OptionOut,
    OptionsIn,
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
        # `RequestValidationError` 대신 `InvalidQuery` 로 RFC 9457 형식 오류를 낸다. 경로마다 오류
        # 형식이 다르면 화면이 오류 처리를 두 가지로 만들어야 하기 때문이다.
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


# 고정 경로 `/test` 를 파라미터 경로보다 먼저 선언한다. 나중에 POST /connections/{connection_id} 가
# 추가되어도 `test` 가 connection_id 로 해석되지 않게 하기 위해서다.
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


@router.post(
    "/options/{connection_type}/{field_name}",
    response_model=OptionList,
    summary="유형별 선택 목록 조회",
)
async def list_options(
    connection_type: Annotated[
        str,
        Path(
            description=(
                "커넥션 유형입니다. `GET /connection-types` 가 등록 가능한 유형을 알려줍니다."
            ),
            examples=["jira"],
        ),
    ],
    field_name: Annotated[
        str,
        Path(
            description=(
                "선택지를 받을 필드의 이름입니다. 그 유형의 `config_schema.properties` 에 "
                "있는 이름이어야 하며, 없는 이름이면 422 입니다. "
                "JIRA 는 `project` 와 `statuses` 입니다."
            ),
            examples=["project"],
        ),
    ],
    payload: Annotated[
        OptionsIn,
        Body(
            openapi_examples={
                "jira_project": {
                    "summary": "JIRA 프로젝트 목록",
                    "description": (
                        "`field_name` 을 `project` 로 두고 접속 정보만 보냅니다. "
                        "자격증명이 여기서 검증되므로, 비밀번호가 틀리면 422 입니다."
                    ),
                    "value": {
                        "config": {
                            "host": "jira.company.internal",
                            "port": 443,
                            "context_path": "/jira",
                            "username": "docbot",
                            "is_ssl": True,
                            "verify_ssl": True,
                        },
                        "secret": "비밀번호",
                    },
                },
                "jira_statuses": {
                    "summary": "JIRA 상태 목록 (프로젝트 지정)",
                    "description": (
                        "`field_name` 을 `statuses` 로 바꾸고, 앞 단계에서 고른 값을 "
                        "`config.project` 에 담습니다. 그 프로젝트에서 실제로 쓰이는 상태만 "
                        "돌아옵니다. `project` 를 빼면 서버 전체의 상태가 돌아옵니다."
                    ),
                    "value": {
                        "config": {
                            "host": "jira.company.internal",
                            "port": 443,
                            "context_path": "/jira",
                            "username": "docbot",
                            "is_ssl": True,
                            "verify_ssl": True,
                            "project": "XM",
                        },
                        "secret": "비밀번호",
                    },
                },
                "no_options": {
                    "summary": "선택지가 없는 유형",
                    "description": (
                        "FTP 와 PostgreSQL 은 목록으로 고를 값이 없어 빈 목록을 반환합니다. "
                        "그 칸은 직접 입력합니다."
                    ),
                    "value": {"config": {}, "secret": None},
                },
            }
        ),
    ],
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> OptionList:
    """등록 폼의 한 칸에 넣을 수 있는 값을 원천에 물어 반환합니다.

    예를 들어 `connection_type=jira` 와 `field_name=project` 로 부르면 그 계정이 볼 수 있는
    JIRA 프로젝트 목록이 돌아옵니다. `field_name=statuses` 로 바꾸면 상태 목록입니다.

    아직 저장하지 않은 접속 정보로 호출합니다. 비밀번호를 본문으로 받기 위해
    POST 입니다. URL 에 실으면 접근 로그에 남습니다.

    `field_name` 은 `GET /connection-types` 의 `config_schema.properties` 에 있는
    필드 이름입니다.

    앞 단계에서 고른 값을 `config` 에 담아 보내면 그 값에 맞춘 목록이 돌아옵니다.
    예를 들어 JIRA 의 상태 목록은 `config.project` 가 있으면 그 프로젝트에서
    실제로 쓰이는 상태만 반환합니다. 없으면 서버 전체의 상태를 반환합니다.

    목록으로 고를 값이 없는 유형은 빈 목록을 반환합니다. 그 칸은 직접 입력합니다.

    거절하는 경우입니다.

    - 모르는 커넥션 유형이면 422 이고 `code` 는 `unknown_type` 입니다.
    - 그 유형에 없는 `field_name` 이면 422 이고 `code` 는 `unknown_field_name` 입니다.
    - 접속 정보가 모자라거나 형식이 틀리면 422 이고 `code` 는 `invalid_config` 입니다.
    - 원천이 거절하거나 닿지 않으면 422 이고 `code` 는 `option_lookup_failed` 입니다.
      연결 시험과 달리 200 으로 끝나지 않습니다. 목록을 받지 못한 것은 결과가
      아니라 실패이기 때문입니다.
    """
    driver = get_driver(connection_type)
    found = await driver.options(
        payload.config,
        payload.secret,
        field_name=field_name,
        timeout_seconds=settings.source_timeout_seconds,
    )
    return OptionList(
        options=[OptionOut(value=option.value, label=option.label) for option in found]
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
        # `secret` 을 보내지 않은 요청은 기존 값을 유지하고, null 로 보낸 요청은 값을 지운다.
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
