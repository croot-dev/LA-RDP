"""스캔 API 라우트를 정의한다. 요청을 `ScanService` 호출로 옮기고 규칙은 서비스에 둔다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from src.api.deps import get_scan_service, get_settings_dep
from src.config import Settings
from src.errors import InvalidQuery
from src.schemas import (
    RerunOut,
    ScanCreate,
    ScanItemOut,
    ScanItemPage,
    ScanOut,
    ScanPage,
    SelectionResult,
    SelectionUpdate,
)
from src.services.scans import ScanService


def _parse_scan_ids(raw: str, limit: int) -> list[int] | None:
    """`?scan_id=12,13` 을 정수 목록으로 바꾼다. 빈 칸은 무시한다.

    200개를 반복 파라미터로 받으면 URL 이 길어져 414 가 될 수 있어 쉼표로 받는다. 숫자가 아닌 값이
    있으면 일부만 처리하지 않고 요청 전체를 거절한다.
    """
    if not raw.strip():
        return None

    found: list[int] = []
    for piece in raw.split(","):
        text = piece.strip()
        if not text:
            continue
        try:
            found.append(int(text))
        except ValueError:
            raise InvalidQuery(f"scan_id 는 콤마로 구분한 정수다: {raw}") from None

    if not found:
        return None
    if len(found) > limit:
        raise InvalidQuery(f"scan_id 는 한 번에 최대 {limit} 개다: {len(found)}")
    return found


router = APIRouter(prefix="/scans", tags=["scans"])


@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ScanOut,
    summary="스캔 요청",
)
async def start_scan(
    payload: ScanCreate,
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ScanOut:
    """커넥션에 연결해 파일 목록을 수집하는 작업을 등록합니다.

    요청을 접수하면 즉시 응답하고, 실제 수집은 백그라운드에서 진행합니다.
    파일이 많은 원천은 수집에 수 분이 걸립니다. 요청을 붙잡은 채로 처리하면
    프록시 타임아웃 때문에 연결이 끊길 수 있어서 이렇게 분리했습니다.

    진행 상태와 수집된 항목 수는 `GET /scans/{scan_id}` 로 조회합니다.

    - `source_path` 는 **어디부터 수집할지**입니다. FTP 는 디렉터리 경로,
      PostgreSQL 은 스키마 이름을 넣습니다.
    - 생략하면 유형별 기본값을 사용합니다. FTP 는 커넥션의 `base_path` 를,
      PostgreSQL 은 `public` 스키마를 사용합니다.
    - FTP 는 값을 지정해도 `base_path` 를 대체하지 않습니다. `base_path`
      아래에 이어 붙인 경로가 최종 수집 대상이 됩니다. 예를 들어
      `base_path=/download` 이고 `source_path=/upload` 이면 실제 대상은
      `/download/upload` 입니다. PostgreSQL 은 값을 지정하면 그 스키마 이름을
      그대로 사용합니다.
    - 커넥션 상태가 `error` 여도 접수합니다. 연결 상태는 참고 정보이며
      스캔을 막는 조건이 아닙니다.
    """
    scan = await service.start(connection_id=payload.connection_id, source_path=payload.source_path)
    return ScanOut.of(scan)


@router.get("/{scan_id}", response_model=ScanOut, summary="스캔 단건 조회")
async def get_scan(
    scan_id: int,
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ScanOut:
    """스캔 하나의 진행 상태와 결과 요약을 조회합니다.

    화면은 스캔이 진행되는 동안 이 API 를 주기적으로 호출해 진행 상태를
    갱신합니다. `status` 가 `running` 인 동안에는 `item_count` 와
    `total_bytes` 가 계속 늘어날 수 있습니다. 존재하지 않는 `scan_id` 를
    요청하면 404를 반환합니다.
    """
    return ScanOut.of(await service.get(scan_id))


@router.post("/{scan_id}/cancel", response_model=ScanOut, summary="스캔 취소")
async def cancel_scan(
    scan_id: int,
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ScanOut:
    """진행 중인 스캔을 취소합니다.

    요청을 받아도 즉시 중단되지는 않습니다. 실행 중이던 배치 처리가 끝나는
    시점에 상태가 `cancelled` 로 바뀌기 때문에, 응답을 받은 직후에도 `status`
    가 아직 `running` 으로 보일 수 있습니다.

    취소하면 그때까지 수집된 항목이 삭제되고, `item_count` 등 집계도
    0으로 돌아갑니다. 되돌릴 수 없는 동작입니다.

    이미 `cancelled` 인 스캔에 다시 요청하면 그 상태 그대로를 반환합니다.
    같은 요청을 두 번 보내도 결과가 같습니다.

    이미 끝난 스캔(`done` · `failed` · `interrupted`)에 취소를 요청하면
    `scan_not_cancellable` 코드와 함께 409를 반환합니다. 항목이 적은 원천은
    스캔이 1초 안에 끝나기 때문에, 사용자가 취소를 누른 시점에 이미 끝나 있는
    경우가 자주 생깁니다. 이때 화면은 이미 완료되어 취소하지 못했다는 사실을
    안내하고, 갱신된 상태가 필요하면 `GET /scans/{scan_id}` 로 다시 조회하십시오.

    존재하지 않는 `scan_id` 를 요청하면 404를 반환합니다.
    """
    return ScanOut.of(await service.cancel(scan_id))


@router.get("/{scan_id}/items", response_model=ScanItemPage, summary="스캔 항목 목록 조회")
async def list_scan_items(
    scan_id: int,
    q: str = "",
    include_archives: bool = False,
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ScanItemPage:
    """스캔으로 수집된 항목 목록을 페이지 단위로 조회합니다.

    - `q` 로 이름과 경로를 검색합니다.
    - `include_archives` 를 `true` 로 지정하지 않으면 압축 파일은 목록에서
      제외됩니다. 이 값은 다시 스캔하지 않아도 즉시 반영되는 조회 필터입니다.
    - `page` 와 `size` 는 공통 페이지네이션 규칙을 따릅니다.

    응답의 `selected_count` 는 현재 페이지가 아니라 이 스캔 전체에서 선택된
    항목 수입니다. 존재하지 않는 `scan_id` 를 요청하면 404를 반환합니다.
    """
    resolved_size = size or settings.page_size_default
    if resolved_size > settings.page_size_max:
        # `RequestValidationError` 대신 `InvalidQuery` 로 RFC 9457 형식 오류를 낸다. 경로마다 오류
        # 형식이 다르면 화면이 오류 처리를 두 가지로 만들어야 하기 때문이다.
        raise InvalidQuery(f"size 는 최대 {settings.page_size_max} 다: {resolved_size}")

    found, selected = await service.list_items(
        scan_id, q=q, include_archives=include_archives, page=page, size=resolved_size
    )
    return ScanItemPage(
        items=[ScanItemOut.of(item) for item in found.items],
        page=found.page,
        size=found.size,
        total=found.total,
        total_pages=found.total_pages,
        selected_count=selected,
    )


@router.patch("/{scan_id}/items", response_model=SelectionResult, summary="스캔 항목 선택 변경")
async def update_selection(
    scan_id: int,
    payload: SelectionUpdate,
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> SelectionResult:
    """스캔 결과 항목의 선택 상태를 변경합니다.

    선택 대상은 두 가지 방식 중 하나로만 지정합니다.

    - `item_ids`: 지정한 항목만 변경합니다. 이때 `q` 와 `include_archives` 는
      적용하지 않습니다.
    - `all`: 현재 필터(`q`, `include_archives`)에 해당하는 항목 전체를 변경합니다.
      항목 수가 많을 때 ID 목록을 모두 전송하지 않기 위한 방식입니다.

    두 값을 함께 보내거나 둘 다 생략하면 422를 반환합니다. 대상이 불분명한
    요청을 전체 선택으로 처리하면 의도하지 않은 대량 변경이 발생하기 때문입니다.

    응답의 `selected_count` 는 필터와 무관하게 해당 스캔에서 선택된 전체 항목 수입니다.
    """
    changed, selected = await service.set_selection(
        scan_id,
        is_selected=payload.is_selected,
        item_ids=None if payload.all else payload.item_ids,
        q=payload.q,
        include_archives=payload.include_archives,
    )
    return SelectionResult(changed=changed, selected_count=selected)


@router.post(
    "/{scan_id}/rerun",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=RerunOut,
    summary="스캔 재실행",
)
async def rerun_scan(
    scan_id: int,
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> RerunOut:
    """같은 커넥션과 경로로 새 스캔을 등록합니다.

    기존 스캔 행을 덮어쓰지 않고 새 `scan_id` 로 스캔을 하나 더 만듭니다.
    이전 스캔의 기록은 그대로 남으므로, 그 결과를 사용한 후속 작업의
    이력을 계속 추적할 수 있습니다.

    응답의 `previous_scan_id` 는 이번 재실행의 기준이 된 이전 스캔의
    `scan_id` 입니다. 이미 `queued` 이거나 `running` 상태인 스캔을 다시
    실행하려 하면 409를 반환합니다.
    """
    fresh, previous_id = await service.rerun(scan_id)
    return RerunOut(**ScanOut.of(fresh).model_dump(), previous_scan_id=previous_id)


@router.get("", response_model=ScanPage, summary="스캔 목록 조회")
async def list_scans(
    scan_id: str = "",
    connection_id: int | None = None,
    source_path: str = "",
    status_filter: str = Query(default="", alias="status"),
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ScanPage:
    """등록된 스캔 목록을 페이지 단위로 조회합니다. 최근에 생성된 순서로 정렬됩니다.

    - `scan_id` 로 특정 스캔들만 조회합니다. `?scan_id=12,13` 처럼 콤마로 구분해
      여러 개를 넘길 수 있습니다. 스캔을 요청한 화면이 응답으로 받은 `scan_id` 를
      보관하고 있다가 그 스캔들의 상태를 한 번에 확인하는 용도입니다. 이 방식으로 조회하면
      다른 사용자가 만든 스캔이 결과에 섞이지 않습니다. 숫자가 아닌 값이 섞여 있으면
      422를 반환합니다.
    - `connection_id` 로 특정 커넥션의 스캔만 조회합니다.
    - `source_path` 로 특정 경로의 스캔만 조회합니다. 같은 경로를 다시
      스캔하기 전에 가장 최근에 끝난 스캔을 찾는 용도로 사용합니다.
    - `status` 로 상태를 지정해 범위를 좁힐 수 있습니다. 알 수 없는 값을
      지정하면 422를 반환합니다.
    - `page` 와 `size` 는 공통 페이지네이션 규칙을 따릅니다.
    """
    resolved_size = size or settings.page_size_default
    if resolved_size > settings.page_size_max:
        # `RequestValidationError` 대신 `InvalidQuery` 로 RFC 9457 형식 오류를 낸다. 경로마다 오류
        # 형식이 다르면 화면이 오류 처리를 두 가지로 만들어야 하기 때문이다.
        raise InvalidQuery(f"size 는 최대 {settings.page_size_max} 다: {resolved_size}")

    scan_ids = _parse_scan_ids(scan_id, settings.page_size_max)

    found = await service.list_scans(
        scan_ids=scan_ids,
        connection_id=connection_id,
        source_path=source_path,
        status=status_filter,
        page=page,
        size=resolved_size,
    )
    return ScanPage(
        items=[ScanOut.of(scan) for scan in found.items],
        page=found.page,
        size=found.size,
        total=found.total,
        total_pages=found.total_pages,
    )


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT, summary="스캔 삭제")
async def delete_scan(
    scan_id: int,
    service: ScanService = Depends(get_scan_service),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> None:
    """스캔을 삭제합니다.

    해당 스캔에 속한 스캔 항목도 함께 삭제됩니다. 존재하지 않는 `scan_id` 를
    요청하면 404를 반환합니다.
    """
    await service.delete(scan_id)
