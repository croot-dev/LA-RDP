"""수집 API. HTTP 요청을 저장소 호출로 옮기는 일만 하고, 전송은 CollectRunner 가 한다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status

from connector.api.deps import (
    get_collect_runner,
    get_collection_repository,
    get_settings_dep,
    require_storage,
)
from connector.config import Settings
from connector.domain import Collection, NewItem, Page
from connector.errors import InvalidCollectRequest, InvalidQuery, NotFound, UnknownConnectionRef
from connector.repositories.collections import CollectionRepository
from connector.schemas import (
    CollectAcceptedOut,
    CollectionCancelOut,
    CollectionItemPage,
    CollectionOut,
    CollectRequestIn,
    ItemReportOut,
    StatusOut,
    StatusQueryIn,
)
from connector.services.collections import CollectRunner, component_version
from connector.storage import parse_s3_uri

# 스토리지 확인을 라우터에 한 번만 건다. 라우트마다 if 를 두면 하나를 빠뜨리고,
# 빠뜨린 그 라우트만 스토리지 없이 200 을 낸다.
router = APIRouter(
    prefix="/collections",
    tags=["collections"],
    dependencies=[Depends(require_storage)],
)


def _new_items(payload: CollectRequestIn, limit: int) -> list[NewItem]:
    """`items` 를 도메인 값으로 옮기면서 접수하기 전에 규칙을 적용한다.

    output_uri 형식을 여기서 검사하는 이유가 있다. 전송 시점에 걸리면 그때는 이미
    티켓이 발행되고 워커가 붙은 뒤라, 오타 하나가 `storage_failed` 라는 전송 실패로
    보고된다. 호출하는 쪽은 스토리지가 고장 난 것으로 이해하게 된다.

    형식의 정본은 `storage.parse_s3_uri` 하나다. 같은 규칙을 여기 다시 적으면
    둘이 갈라지는 날 접수는 통과하는데 전송이 실패한다.
    """
    if not payload.items:
        raise InvalidCollectRequest("items 가 비어 있다. 0개를 수집하는 것은 대부분 실수다")
    if len(payload.items) > limit:
        raise InvalidCollectRequest(f"items 는 한 번에 최대 {limit} 개다: {len(payload.items)}")

    found = []
    for item in payload.items:
        try:
            parse_s3_uri(item.output_uri)
        except ValueError as exc:
            raise InvalidCollectRequest(
                f"output_uri 가 s3://버킷/키 형태가 아니다: file_ref={item.file_ref} ({exc})"
            ) from None
        found.append(NewItem(item.file_ref, item.source_path, item.output_uri))
    return found


def _must_match(payload: CollectRequestIn, existing: Collection) -> None:
    """이어 붙일 때 요청의 나머지 값이 저장된 것과 같은지 본다.

    **워커는 커넥션도 콜백 주소도 요청이 아니라 `collections` 행에서 뽑는다**
    (`_CLAIM_ONE` 의 `JOIN ... WHERE c.job_connection_ref = $1`). 그래서 다른
    값을 받아 조용히 버리면 커넥션 A 에서 파일을 가져오면서 B 로 접수됐다고
    말하게 되고, 콜백 주소를 바꿔 보내도 옛 주소로 간다. 값을 무시하는 대신
    거절한다. `extra="forbid"` 를 둔 것과 같은 이유다.

    나중에 `callback_url` 은 바꿀 수 있다는 쪽으로 규칙을 완화하는 것은 앞뒤 호환이다.
    반대 방향은 아니다.
    """
    differing = [
        f"{name}={given!r} (저장된 값 {stored!r})"
        for name, given, stored in (
            ("job_connection_ref", payload.job_connection_ref, existing.job_connection_ref),
            ("source_path", payload.source_path, existing.source_path),
            ("callback_url", payload.callback_url, existing.callback_url),
        )
        if given != stored
    ]
    if differing:
        raise InvalidCollectRequest(
            f"collection_id={existing.collection_id} 에 이어 붙이려면 나머지 값이 "
            f"저장된 것과 같아야 한다: {', '.join(differing)}"
        )


async def _require(repository: CollectionRepository, collection_id: int) -> Collection:
    collection = await repository.get(collection_id)
    if collection is None:
        raise NotFound(f"수집 요청을 찾지 못했다: {collection_id}")
    return collection


def _resolved_size(size: int | None, settings: Settings) -> int:
    """페이지 크기 규칙은 스캔과 같다. 이 API 만 다르면 화면이 분기를 두 벌 갖는다."""
    resolved = size or settings.page_size_default
    if resolved > settings.page_size_max:
        raise InvalidQuery(f"size 는 최대 {settings.page_size_max} 다: {resolved}")
    return resolved


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CollectAcceptedOut,
    summary="수집 요청 접수",
)
async def accept_collection(
    payload: CollectRequestIn,
    repository: CollectionRepository = Depends(get_collection_repository),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    runner: CollectRunner | None = Depends(get_collect_runner),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> CollectAcceptedOut:
    """파일 목록을 받아 파일마다 티켓을 발행하고 큐에 넣습니다.

    요청을 접수하면 즉시 응답하고, 실제 전송은 백그라운드 워커가 진행합니다.
    파일 하나에 수 시간이 걸릴 수 있어 동기로 처리할 수 없습니다.

    **응답에 티켓 목록을 싣지 않습니다.** 티켓은 콜백과 조회 응답에 `file_ref`
    와 나란히 실려 갑니다. 여기에 전부 실으면 응답이 중간에 끊겼을 때 티켓은
    발행됐는데 부르는 쪽은 그것을 모르는 상태가 됩니다.

    `output_uri` 는 부르는 쪽이 정해서 넘깁니다. 같은 요청이 두 번 처리돼도
    같은 자리에 같은 결과가 쓰이므로 멱등키를 따로 요구하지 않습니다.

    **응답을 못 받았을 때는 `POST /collections/status` 를 `file_refs` 로 물어
    되짚습니다.** 접수된 파일에는 이미 티켓이 있으므로 거기서 보입니다.

    `collection_id` 는 부르는 쪽이 **의도적으로** 한 요청을 나눠 보낼 때 씁니다.
    주면 그 요청에 이어 붙이고, 이미 티켓이 있는 `file_ref` 는
    `duplicate_count` 로 세고 다시 만들지 않습니다. 이때 `job_connection_ref`,
    `source_path`, `callback_url` 은 저장된 값과 같아야 합니다.

    거절하는 경우입니다.

    - `items` 가 비어 있거나 상한을 넘으면 400 입니다. 조용히 자르지 않습니다.
    - `output_uri` 가 `s3://버킷/키` 형태가 아니면 400 입니다.
    - `job_connection_ref` 로 커넥션을 찾지 못하면 400 입니다.
    - `collection_id` 를 주면서 나머지 값을 다르게 보내면 400 입니다.
    - `collection_id` 가 가리키는 요청이 없으면 404 입니다.
    - 오브젝트 스토리지 설정이 없으면 503 입니다.
    """
    items = _new_items(payload, settings.collect_max_items_per_request)

    # 워커가 쓰는 것과 같은 방식으로 해석해야 한다. 여기서만 다르게 해석하면 접수는
    # 통과하고 전송이 connection_not_found 로 실패한다.
    if await repository.fetch_connection(payload.job_connection_ref) is None:
        raise UnknownConnectionRef(f"커넥션을 찾지 못했다: {payload.job_connection_ref}")

    if payload.collection_id is None:
        collection_id, accepted, duplicate = await repository.create(
            job_connection_ref=payload.job_connection_ref,
            source_path=payload.source_path,
            callback_url=payload.callback_url,
            items=items,
        )
    else:
        # collections 와 collection_items 사이에 FK 가 없다. 확인 없이 넣으면
        # 어느 요청에도 안 딸린 티켓이 남고 그것은 아무도 조회하지 않는다.
        existing = await _require(repository, payload.collection_id)
        _must_match(payload, existing)
        collection_id = existing.collection_id
        accepted, duplicate = await repository.add_items(collection_id, items)

    if runner is not None:
        # 폴링 주기를 기다리지 않고 바로 한 주기 돌게 한다.
        runner.wake()

    return CollectAcceptedOut(
        collection_id=collection_id, accepted_count=accepted, duplicate_count=duplicate
    )


@router.post("/status", response_model=StatusOut, summary="수집 상태 벌크 조회")
async def query_status(
    payload: StatusQueryIn,
    repository: CollectionRepository = Depends(get_collection_repository),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> StatusOut:
    """여러 파일의 상태를 한 번에 조회합니다.

    `file_refs` 나 `ticket_ids` 중 하나만 보냅니다. 둘 다 보내거나 둘 다
    비우면 422 입니다. 부르는 쪽은 자기가 붙인 `file_ref` 로 모든 것을 되짚을
    수 있으므로 티켓 대응표를 따로 만들지 않아도 됩니다.

    건당 조회를 두지 않은 이유는 규모입니다. 파일 10만 개를 2분마다 물으면
    초당 800 요청이 됩니다.

    한 번에 물을 수 있는 개수에 상한이 있고, 넘기면 400 입니다.

    **이 조회는 콜백을 대신하지 않습니다.** 여기서 읽었다고 그 항목을 보고한
    것으로 치지 않으므로, 콜백은 콜백대로 갑니다.
    """
    file_refs = payload.file_refs or []
    ticket_ids = payload.ticket_ids or []
    limit = settings.collect_max_tickets_per_query
    asked = len(file_refs) + len(ticket_ids)
    if asked > limit:
        raise InvalidCollectRequest(f"한 번에 최대 {limit} 개를 물을 수 있다: {asked}")

    if file_refs:
        reports = await repository.reports_by_file_ref(file_refs)
    else:
        reports = await repository.reports_by_ticket_id(ticket_ids)

    tag = component_version()
    return StatusOut(reports=[ItemReportOut.of(report, tag) for report in reports])


@router.get("/{collection_id}", response_model=CollectionOut, summary="수집 요청 단건 조회")
async def get_collection(
    collection_id: int,
    repository: CollectionRepository = Depends(get_collection_repository),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> CollectionOut:
    """수집 요청 하나의 진행 상황과 건수를 조회합니다.

    `item_count` 는 티켓이 만들어진 파일 수이고, `succeeded_count` 와
    `failed_count` 는 끝난 파일 수입니다. 셋을 빼면 아직 진행 중인 수가
    나옵니다.

    원천에 닿지 못하는 동안 항목은 `queued` 로 남습니다. 그동안 여기 건수는
    늘지 않고, 그 상태가 실제 상태입니다.

    존재하지 않는 `collection_id` 를 요청하면 404를 반환합니다.
    """
    return CollectionOut.of(await _require(repository, collection_id))


@router.get(
    "/{collection_id}/items",
    response_model=CollectionItemPage,
    summary="수집 항목 목록 조회",
)
async def list_collection_items(
    collection_id: int,
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    repository: CollectionRepository = Depends(get_collection_repository),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> CollectionItemPage:
    """수집 요청 하나에 딸린 항목을 페이지 단위로 조회합니다.

    항목 하나의 모양은 `POST /collections/status` 의 결과와 같습니다. 티켓
    번호 순서로 정렬합니다.

    `page` 와 `size` 는 공통 페이지네이션 규칙을 따릅니다. 존재하지 않는
    `collection_id` 를 요청하면 404를 반환합니다.
    """
    resolved = _resolved_size(size, settings)
    await _require(repository, collection_id)

    reports, total = await repository.list_items(collection_id, page=page, size=resolved)
    found = Page(items=list(reports), page=page, size=resolved, total=total)
    tag = component_version()
    return CollectionItemPage(
        items=[ItemReportOut.of(report, tag) for report in reports],
        page=found.page,
        size=found.size,
        total=found.total,
        total_pages=found.total_pages,
    )


@router.post(
    "/{collection_id}/cancel",
    response_model=CollectionCancelOut,
    summary="수집 요청 취소",
)
async def cancel_collection(
    collection_id: int,
    repository: CollectionRepository = Depends(get_collection_repository),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> CollectionCancelOut:
    """수집 요청을 취소합니다.

    **대기 중인 항목만 바뀝니다.** 이미 전송 중인 항목은 건드리지 않습니다.
    전송을 중간에 끊으면 오브젝트 스토리지에 잘린 파일이 남기 때문입니다.
    워커는 그 파일을 다 옮긴 뒤 다음 항목을 집을 때 멈춥니다. 그래서 취소
    반응 시간은 가장 큰 파일 하나를 옮기는 시간입니다.

    **이미 적재한 파일은 지우지 않습니다.** 지우는 것은 되돌릴 수 없고, 같은
    자리에 다른 실행의 결과가 있을 수도 있습니다.

    `cancelled_count` 는 이번 호출로 `cancelled` 가 된 항목 수입니다. 이미
    취소된 요청에 다시 호출하면 0 입니다. 존재하지 않는 `collection_id` 를
    요청하면 404를 반환합니다.
    """
    # 확인을 먼저 한다. 없는 번호에 UPDATE 를 한 번 실행하고 나서 404 를 내면
    # 결과는 같지만 없는 것에 쓰기를 한 것이다.
    await _require(repository, collection_id)
    cancelled = await repository.cancel(collection_id)
    collection = await _require(repository, collection_id)
    return CollectionCancelOut(
        **CollectionOut.of(collection).model_dump(), cancelled_count=cancelled
    )
