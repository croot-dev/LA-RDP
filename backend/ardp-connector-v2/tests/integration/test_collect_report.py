"""완료 보고. 콜백이 실패해도 묻히지 않는지 봅니다."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from importlib.metadata import version as pkg_version

import httpx
import pytest

from connector.domain import NewItem
from connector.enums import CollectErrorCode
from connector.repositories.collections import CollectionRepository
from connector.services import collections as collect_service
from connector.services.collections import CollectRunner

pytestmark = pytest.mark.asyncio

_CALLBACK_URL = "http://orchestrator.test/collections/callback"


# ── 도구 ────────────────────────────────────────────────────────────
async def _seed_terminal_items(
    repository: CollectionRepository, *, ref: str, callback_url: str | None, count: int
) -> tuple[int, list[int]]:
    """컬렉션 하나와 이미 끝난 항목들을 만든다.

    실제 전송은 하지 않는다. `claim_one` 으로 `running` 을 거쳐 곧바로
    `mark_succeeded` 로 종료시킨다. 이 테스트군이 보는 것은 전송이 아니라
    이미 끝난 것을 어떻게 알리는가다.
    """
    collection_id, accepted, _ = await repository.create(
        job_connection_ref=ref,
        source_path="/",
        callback_url=callback_url,
        items=[NewItem(f"f-{i}", f"/f-{i}.csv", f"s3://ardp/jobs/f-{i}.csv") for i in range(count)],
    )
    assert accepted == count, "항목이 실제로 들어갔는지부터 본다"

    ticket_ids = []
    for _ in range(count):
        item = await repository.claim_one(job_connection_ref=ref, worker_id="seed")
        assert item is not None
        await repository.mark_succeeded(
            item.ticket_id, output_uri=item.output_uri, size_bytes=10, source_hash="sha256:x"
        )
        ticket_ids.append(item.ticket_id)
    return collection_id, ticket_ids


async def _reported_ats(pool, ticket_ids: list[int]) -> list[object]:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT reported_at FROM ardp.collection_items WHERE ticket_id = ANY($1) "
            "ORDER BY ticket_id",
            ticket_ids,
        )
    return [row["reported_at"] for row in rows]


def _mock_client_factory(
    handler: Callable[[httpx.Request], httpx.Response],
) -> Callable[[], httpx.AsyncClient]:
    """`_new_http_client` 를 대신할 팩토리. 실제 네트워크 대신 `MockTransport` 를 문다."""

    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    return factory


# ── 콜백 ────────────────────────────────────────────────────────────
async def test_a_finished_item_is_sent_to_the_callback(pool, settings, monkeypatch):
    """종료된 항목이 콜백으로 나갑니다."""
    repository = CollectionRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    collection_id, (ticket_id,) = await _seed_terminal_items(
        repository, ref="jc-1", callback_url=_CALLBACK_URL, count=1
    )

    runner = CollectRunner(pool, settings)
    dispatched = await runner.report_once()

    # 보내려고 했다가 아니라 실제로 나갔는지를 확인한다. 요청이 실제로 잡혔는지부터 본다.
    assert len(sent) == 1, "콜백이 실제로 나갔는지부터 본다"
    assert dispatched == 1
    body = sent[0]
    assert body["collection_id"] == collection_id
    (report,) = body["reports"]
    assert report["ticket_id"] == ticket_id
    assert report["file_ref"] == "f-0"
    assert report["state"] == "succeeded"
    assert report["component_version"] == pkg_version("ardp-connector-v2")

    (reported_at,) = await _reported_ats(pool, [ticket_id])
    assert reported_at is not None


async def test_a_failed_callback_is_retried_next_time(pool, settings, monkeypatch):
    """2xx 를 못 받으면 reported_at 을 안 채웁니다.

    콜백이 유실돼도 다음 주기에 다시 잡힙니다. 묻힌 채로 끝나지 않습니다.
    """
    repository = CollectionRepository(pool)
    sent: list[dict] = []
    # 첫 호출은 500, 그다음부터는 200 이다. 재시도가 실제로 다시 나가는지 확인한다.
    statuses = iter([500])

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(next(statuses, 200))

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    _, (ticket_id,) = await _seed_terminal_items(
        repository, ref="jc-2", callback_url=_CALLBACK_URL, count=1
    )
    runner = CollectRunner(pool, settings)

    first = await runner.report_once()
    assert first == 0, "500 을 받았으니 보낸 것으로 치면 안 된다"
    assert len(sent) == 1, "시도는 했어야 한다. 보내려는 동작 자체는 일어난다"
    (reported_at,) = await _reported_ats(pool, [ticket_id])
    assert reported_at is None, "실패한 콜백인데 reported_at 이 채워졌다"

    second = await runner.report_once()
    assert second == 1
    assert len(sent) == 2, "다음 주기에 같은 항목을 다시 보냈어야 한다"
    (reported_at,) = await _reported_ats(pool, [ticket_id])
    assert reported_at is not None


async def test_a_collection_without_a_callback_url_is_skipped(pool, settings, monkeypatch):
    """콜백 주소가 없으면 폴링으로만 알립니다. 수집 자체는 정상입니다."""
    repository = CollectionRepository(pool)

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("callback_url 이 없는 컬렉션인데 콜백을 보내려고 했다")

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    collection_id, (ticket_id,) = await _seed_terminal_items(
        repository, ref="jc-3", callback_url=None, count=1
    )
    runner = CollectRunner(pool, settings)

    dispatched = await runner.report_once()
    assert dispatched == 0

    (reported_at,) = await _reported_ats(pool, [ticket_id])
    assert reported_at is None

    # 수집 자체는 정상이다. 폴링(상태 조회)으로 결과를 그대로 볼 수 있다.
    (report,) = await repository.reports_by_ticket_id([ticket_id])
    assert report.state == "succeeded"


async def test_a_collection_without_a_callback_url_leaves_the_pending_query(pool):
    """콜백 주소가 없는 컬렉션은 보고 대상 조회에 아예 나오지 않습니다.

    ── 왜 조회에서 걸러야 하는가 ─────────────────────────────────
    `report_once` 가 그것을 건너뛰면서 `reported_at` 을 안 채우므로, 그 행들은
    부분 인덱스 `collection_items_unreported` 에 영원히 남는다. 서비스 층에서만
    거르지 않으면 보고 주기(기본 5초)마다 그 행 전부를 `DISTINCT` 로 다시 조회한다.
    10만 건 시나리오에서는 줄지 않고 늘어나기만 하는 상시 부하가 된다.

    ── 무엇이 이 테스트를 빨갛게 만드는가 ────────────────────────
    `_COLLECTIONS_WITH_UNREPORTED` 에서 `AND c.callback_url IS NOT NULL` 을
    빼면 빨개진다. 콜백 있는 컬렉션도 같이 넣어 두는 이유는, 조회가 통째로
    비어도 통과하는 테스트가 되지 않게 하기 위해서다.
    """
    repository = CollectionRepository(pool)
    silent_id, _ = await _seed_terminal_items(repository, ref="jc-9", callback_url=None, count=1)
    loud_id, _ = await _seed_terminal_items(
        repository, ref="jc-9", callback_url=_CALLBACK_URL, count=1
    )

    pending = dict(await repository.collections_pending_report())

    assert loud_id in pending, "콜백 있는 컬렉션이 없으면 이 조회는 아무것도 증명하지 않는다"
    assert pending[loud_id] == _CALLBACK_URL
    assert silent_id not in pending
    assert all(url is not None for url in pending.values())


async def test_items_are_reported_in_batches(pool, settings, monkeypatch):
    """파일마다 보내지 않습니다. 10만 건이면 요청이 10만 번입니다."""
    repository = CollectionRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    batch_size = 3
    total = 7  # 배치 크기의 배수가 아니어야 마지막 배치가 나머지임을 확인할 수 있다.
    _, ticket_ids = await _seed_terminal_items(
        repository, ref="jc-4", callback_url=_CALLBACK_URL, count=total
    )
    batched_settings = settings.model_copy(update={"collect_report_batch_size": batch_size})
    runner = CollectRunner(pool, batched_settings)

    expected_calls = math.ceil(total / batch_size)
    for call_index in range(expected_calls):
        dispatched = await runner.report_once()
        # 항목 하나만 넣었으면 배치가 없어도 이 assert 는 통과한다. 그래서
        # 배치 크기보다 넉넉한 total 을 넣고, 몇 번 만에 끝나는지를 셌다.
        assert dispatched > 0, f"{call_index + 1}번째 호출인데 아무것도 안 보냈다"

    # 다 보낸 뒤에는 더 보낼 것이 없다. 배치가 없다면 여기 오기 전에 이미 다 나갔을 것이다.
    assert await runner.report_once() == 0
    assert len(sent) == expected_calls, "요청 횟수가 항목 수가 아니라 배치 수여야 한다"
    assert [len(body["reports"]) for body in sent] == [3, 3, 1]
    assert sum(len(body["reports"]) for body in sent) == total

    reported_ats = await _reported_ats(pool, ticket_ids)
    assert all(at is not None for at in reported_ats)


# ── 폴링 ────────────────────────────────────────────────────────────
async def test_polling_does_not_stop_the_callback(pool, settings, monkeypatch):
    """폴링은 조회일 뿐입니다.

    폴링했다고 reported_at 을 채우면 콜백 경로가 조용히 죽습니다.

    처음에는 폴링 경로(`GET /collections/{id}`)가 아직 없다는 이유로(Task 10)
    `report_once()` 를 부르지 않고 저장소 조회만으로 검증하려 했다. 그런데
    `callback_url` 이 있으면 `report_once()` 가 실제 네트워크를 열 것이라는 전제
    자체가 틀렸다. `_mock_client_factory` 로 이미 세 테스트가 그것을 실제 네트워크
    없이 대신하고 있다. 그래서 여기서도 콜백 경로를 켜 둔 채로 검증한다.
    폴링이 실제로 쓰는 조회(`reports_by_ticket_id`)를 먼저 부르고, 그 뒤에도
    `report_once()` 가 그 항목을 실제로 보내는지 확인한다.
    """
    repository = CollectionRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    _, (ticket_id,) = await _seed_terminal_items(
        repository, ref="jc-5", callback_url=_CALLBACK_URL, count=1
    )

    # 폴링이 실제로 쓰는 조회를 두 번 부른다. 조회 자체가 부작용을 남기는지 확인한다.
    for _ in range(2):
        (report,) = await repository.reports_by_ticket_id([ticket_id])
        assert report.state == "succeeded"

    (reported_at,) = await _reported_ats(pool, [ticket_id])
    assert reported_at is None, "조회만 했는데 reported_at 이 채워졌다"

    runner = CollectRunner(pool, settings)
    dispatched = await runner.report_once()

    # 폴링이 콜백 경로를 죽였다면 여기서 아무것도 안 나간다.
    assert len(sent) == 1, "폴링 뒤에도 콜백이 실제로 나가야 한다"
    assert dispatched == 1
    (reported_at,) = await _reported_ats(pool, [ticket_id])
    assert reported_at is not None


# ── 회복 ────────────────────────────────────────────────────────────
async def test_a_connection_failure_does_not_stop_reporting(pool, settings, monkeypatch):
    """콜백 서버에 아예 닿지 못해도 항목을 잃지 않습니다.

    `httpx.HTTPError` 만 잡으면 될 것 같지만 실제로는 `httpx.InvalidURL` 이
    그 하위가 아니고, 잘못된 스킴은 `ValueError` 로도 온다. 여기서는 그중
    가장 흔한 실패인 연결 실패(`httpx.ConnectError`)를 실제로 겪어 본다.
    """
    repository = CollectionRepository(pool)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("연결이 안 된다", request=request)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    _, (ticket_id,) = await _seed_terminal_items(
        repository, ref="jc-6", callback_url=_CALLBACK_URL, count=1
    )
    runner = CollectRunner(pool, settings)

    dispatched = await runner.report_once()
    assert dispatched == 0, "연결 자체가 안 됐으니 보낸 것으로 치면 안 된다"

    (reported_at,) = await _reported_ats(pool, [ticket_id])
    assert reported_at is None


async def test_a_failed_item_reports_its_error(pool, settings, monkeypatch):
    """실패한 항목의 error_code·error 가 그대로 실려 나갑니다.

    5건 전부 succeeded 로만 시드하면 이 필드가 한 번도 채워진 채 나가는지
    확인할 방법이 없다. `size_bytes` 를 0 으로 채우는 것 같은 실수도 여기서만
    잡힌다.
    """
    repository = CollectionRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    collection_id, accepted, _ = await repository.create(
        job_connection_ref="jc-7",
        source_path="/",
        callback_url=_CALLBACK_URL,
        items=[NewItem("f-0", "/f-0.csv", "s3://ardp/jobs/f-0.csv")],
    )
    assert accepted == 1
    item = await repository.claim_one(job_connection_ref="jc-7", worker_id="seed")
    assert item is not None
    await repository.mark_failed(
        item.ticket_id, code=CollectErrorCode.SOURCE_NOT_FOUND, message="원본을 찾지 못했다"
    )

    runner = CollectRunner(pool, settings)
    dispatched = await runner.report_once()
    assert dispatched == 1

    (body,) = sent
    assert body["collection_id"] == collection_id
    (report,) = body["reports"]
    assert report["state"] == "failed"
    assert report["error_code"] == "source_not_found"
    assert report["error"] == "원본을 찾지 못했다"
    assert report["output_uri"] == "s3://ardp/jobs/f-0.csv"
    assert report["size_bytes"] is None
    assert report["source_hash"] is None
