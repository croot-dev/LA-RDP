"""수집 요청(`POST /main/execute`)을 검증해 저장소에 접수한다.

실제 전송은 `CollectRunner` 가 한다.
"""

from __future__ import annotations

from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, status

from src.api.deps import (
    get_collect_repository,
    get_collect_runner,
    get_settings_dep,
    require_storage,
)
from src.config import Settings
from src.errors import InvalidExecuteRequest, UnknownJobConnection
from src.repositories.collect_runs import CollectRunRepository
from src.schemas import ExecuteAcceptedOut, ExecuteIn
from src.services.collect import CollectRunner, component_version
from src.storage import parse_s3_uri

# 스토리지 설정 확인을 라우터 의존성으로 한 번만 적용한다. 라우트마다 두면 빠뜨리기 쉽기 때문이다.
router = APIRouter(prefix="/main", tags=["main"], dependencies=[Depends(require_storage)])


def run_id_of(callback_url: str) -> str:
    """`callback_url` 경로의 마지막 세그먼트를 run_id 로 꺼낸다.

    UUID 가 아니면 `InvalidExecuteRequest` 를 낸다.
    """
    path = urlsplit(callback_url).path.rstrip("/")
    last = path.rsplit("/", 1)[-1]
    try:
        return str(UUID(last))
    except ValueError:
        raise InvalidExecuteRequest(
            f"callback_url 의 마지막 경로 세그먼트가 run_id(UUID) 가 아니다: {last!r}"
        ) from None


def output_prefix_of(output_uri: str) -> str:
    """`output_uri` 가 슬래시로 끝나는 `s3://버킷/키/` 프리픽스인지 확인하고 그대로 반환한다."""
    if not output_uri.endswith("/"):
        raise InvalidExecuteRequest(
            f"output_uri 는 슬래시로 끝나는 프리픽스여야 한다: {output_uri!r}"
        )
    try:
        parse_s3_uri(output_uri)
    except ValueError as exc:
        raise InvalidExecuteRequest(f"output_uri 가 s3://버킷/키/ 형태가 아니다: {exc}") from None
    return output_uri


@router.post(
    "/execute",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ExecuteAcceptedOut,
    summary="수집 요청 접수",
)
async def execute(
    payload: ExecuteIn,
    repository: CollectRunRepository = Depends(get_collect_repository),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    runner: CollectRunner | None = Depends(get_collect_runner),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> ExecuteAcceptedOut:
    """원천의 항목 1건을 오브젝트 스토리지로 옮겨 달라는 요청을 접수합니다.

    접수하면 즉시 202 로 응답하고, 실제 전송은 백그라운드 워커가 진행합니다.
    끝나면 `callback_url` 로 결과를 1번 보냅니다. 본문은
    `{status, status_msg, output_uri, component_version}` 이고 `status` 는
    `COMPLETED` 또는 `FAILED` 입니다.

    **같은 run 을 다시 보내도 안전합니다.** `callback_url` 의 run_id 로 판단합니다.

    - 처음 온 run 이면 큐에 넣습니다.
    - 대기 중이거나 전송 중이면 아무것도 하지 않습니다.
    - 실패로 끝난 run 이면 다시 큐에 넣습니다. 오케스트레이터가 재시도를 만든 것입니다.
    - 성공으로 끝난 run 이면 전송하지 않고 콜백만 다시 보냅니다. 콜백이 유실된 것입니다.

    `output_uri` 는 슬래시로 끝나는 `s3://버킷/키/` 프리픽스입니다. 그 안의 파일 이름은
    커넥터가 정합니다. FTP 는 원본 이름 그대로이고, PostgreSQL 테이블은 `schema.table.csv` 입니다.

    거절하는 경우입니다.

    - `callback_url` 에 run_id 가 없거나 `output_uri` 가 `s3://` 프리픽스가 아니면 422 입니다.
    - `parameters.job_connection_id` 로 접속 정보를 찾지 못하면 400 입니다.
    - 접속 정보를 조회하는 것 자체가 실패하면 503 입니다. 다시 보내면 됩니다.
    - 오브젝트 스토리지 설정이 없으면 503 입니다.
    """
    run_id = run_id_of(payload.callback_url)
    output_prefix = output_prefix_of(payload.output_uri)
    job_connection_id = payload.parameters.job_connection_id

    # 워커와 같은 조회로 접속 정보 사본을 확인한다. 조회 방식이 다르면 접수는 통과하고 전송이
    # connection_not_found 로 실패하기 때문이다.
    if await repository.fetch_connection(job_connection_id) is None:
        raise UnknownJobConnection(
            f"접속 정보 사본을 찾지 못했다: job_connection_id={job_connection_id}"
        )

    await repository.accept(
        run_id=run_id,
        job_connection_id=job_connection_id,
        source_path=payload.input_uri,
        output_prefix=output_prefix,
        callback_url=payload.callback_url,
    )
    if runner is not None:
        # 디스패처가 폴링 주기를 기다리지 않고 바로 대기 run 을 확인하게 한다.
        runner.wake()

    return ExecuteAcceptedOut(component_version=component_version())
