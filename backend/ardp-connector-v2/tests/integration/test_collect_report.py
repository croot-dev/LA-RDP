"""완료 보고. run 마다 자기 주소로 1번 나가고, 실패해도 묻히지 않는지 본다."""

from __future__ import annotations

import json
from collections.abc import Callable
from importlib.metadata import version as pkg_version
from uuid import uuid4

import httpx
import pytest

from connector.enums import CollectErrorCode
from connector.repositories.collect_runs import CollectRunRepository
from connector.services import collect as collect_service
from connector.services.collect import CollectRunner

pytestmark = pytest.mark.asyncio

_FILER = "http://filer.test/buckets"


def _callback(run_id: str) -> str:
    return f"http://orchestrator.test/callback/{run_id}?t=token"


# ── 도구 ────────────────────────────────────────────────────────────
async def _seed_succeeded(repository: CollectRunRepository, *, count: int) -> list[str]:
    """이미 성공으로 끝난 run 들을 만든다.

    실제 전송은 하지 않는다. `claim_one` 으로 `running` 을 거쳐 곧바로
    `mark_succeeded` 로 종료시킨다. 이 테스트군이 보는 것은 전송이 아니라
    이미 끝난 것을 어떻게 알리는가다.
    """
    run_ids = []
    for index in range(count):
        run_id = str(uuid4())
        prefix = f"s3://ardp/job/1/3/{run_id}/"
        outcome = await repository.accept(
            run_id=run_id,
            job_connection_id=1,
            source_path=f"/f-{index}.csv",
            output_prefix=prefix,
            callback_url=_callback(run_id),
        )
        assert outcome == "queued", "run 이 실제로 들어갔는지부터 본다"
        claimed = await repository.claim_one(job_connection_id=1, worker_id="seed")
        assert claimed is not None
        await repository.mark_succeeded(
            claimed.run_id,
            output_uri=prefix + f"f-{index}.csv",
            size_bytes=10,
            source_hash="sha256:x",
        )
        run_ids.append(run_id)
    return run_ids


async def _reported_ats(pool, run_ids: list[str]) -> list[object]:
    found = []
    async with pool.acquire() as conn:
        for run_id in run_ids:
            found.append(
                await conn.fetchval(
                    "SELECT reported_at FROM ardp.collect_runs WHERE run_id = $1::uuid", run_id
                )
            )
    return found


def _mock_client_factory(
    handler: Callable[[httpx.Request], httpx.Response],
) -> Callable[[], httpx.AsyncClient]:
    """`_new_http_client` 를 대신할 팩토리. 실제 네트워크 대신 `MockTransport` 를 쓴다."""

    def factory() -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(handler))

    return factory


@pytest.fixture()
def report_settings(settings):
    return settings.model_copy(update={"s3_filer_url": _FILER})


# ── 콜백 ────────────────────────────────────────────────────────────
async def test_a_finished_run_is_sent_to_its_own_callback(pool, report_settings, monkeypatch):
    """종료된 run 이 자기 `callback_url` 로 계약 모양 그대로 나간다."""
    repository = CollectRunRepository(pool)
    sent: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append((str(request.url), json.loads(request.content)))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))
    (run_id,) = await _seed_succeeded(repository, count=1)

    runner = CollectRunner(pool, report_settings)
    dispatched = await runner.report_once()

    assert len(sent) == 1, "콜백이 실제로 나갔는지부터 본다"
    assert dispatched == 1
    url, body = sent[0]
    assert url == _callback(run_id)
    assert body["status"] == "COMPLETED"
    assert json.loads(body["status_msg"]) == {"size_bytes": 10, "source_hash": "sha256:x"}
    # 오케스트레이터가 준 것과 같은 HTTP 형태로 돌려준다.
    # 그쪽이 s3:// 로 접어 프리픽스 하위인지 본다.
    assert body["output_uri"] == f"{_FILER}/ardp/job/1/3/{run_id}/f-0.csv"
    assert body["component_version"] == pkg_version("ardp-connector-v2")

    (reported_at,) = await _reported_ats(pool, [run_id])
    assert reported_at is not None


async def test_each_run_goes_to_a_different_address(pool, report_settings, monkeypatch):
    """묶어 보내지 않는다. 주소가 run 마다 다르다."""
    repository = CollectRunRepository(pool)
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))
    run_ids = await _seed_succeeded(repository, count=3)

    dispatched = await CollectRunner(pool, report_settings).report_once()

    assert dispatched == 3
    assert sorted(urls) == sorted(_callback(run_id) for run_id in run_ids)


async def test_a_failed_callback_is_retried_next_time(pool, report_settings, monkeypatch):
    """2xx 를 못 받으면 reported_at 을 안 채운다. 다음 주기에 다시 잡힌다."""
    repository = CollectRunRepository(pool)
    sent: list[dict] = []
    statuses = iter([500])

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(next(statuses, 200))

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))
    (run_id,) = await _seed_succeeded(repository, count=1)
    runner = CollectRunner(pool, report_settings)

    first = await runner.report_once()
    assert first == 0, "500 을 받았으니 보낸 것으로 치면 안 된다"
    assert len(sent) == 1, "시도는 했어야 한다"
    (reported_at,) = await _reported_ats(pool, [run_id])
    assert reported_at is None, "실패한 콜백인데 reported_at 이 채워졌다"

    second = await runner.report_once()
    assert second == 1
    assert len(sent) == 2, "다음 주기에 같은 run 을 다시 보냈어야 한다"
    (reported_at,) = await _reported_ats(pool, [run_id])
    assert reported_at is not None


async def test_a_cycle_sends_at_most_the_batch_size(pool, report_settings, monkeypatch):
    """한 주기에 보내는 수에 상한이 있다. 상한이 한 주기의 길이를 정한다."""
    repository = CollectRunRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))
    run_ids = await _seed_succeeded(repository, count=7)
    runner = CollectRunner(
        pool, report_settings.model_copy(update={"collect_report_batch_size": 3})
    )

    assert [await runner.report_once() for _ in range(3)] == [3, 3, 1]
    assert await runner.report_once() == 0
    assert len(sent) == 7
    assert all(at is not None for at in await _reported_ats(pool, run_ids))


# ── 회복 ────────────────────────────────────────────────────────────
async def test_a_connection_failure_does_not_stop_the_others(pool, report_settings, monkeypatch):
    """한 주소에 닿지 못해도 나머지 run 의 보고는 나간다."""
    repository = CollectRunRepository(pool)
    dead, alive = await _seed_succeeded(repository, count=2)
    delivered: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if dead in str(request.url):
            raise httpx.ConnectError("연결이 안 된다", request=request)
        delivered.append(str(request.url))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    dispatched = await CollectRunner(pool, report_settings).report_once()

    assert dispatched == 1
    assert delivered == [_callback(alive)]
    dead_at, alive_at = await _reported_ats(pool, [dead, alive])
    assert dead_at is None, "연결 자체가 안 됐으니 보낸 것으로 치면 안 된다"
    assert alive_at is not None


async def test_a_failed_run_reports_its_error(pool, report_settings, monkeypatch):
    """실패한 run 은 FAILED 와 사유를 싣고, 산출물 위치는 비어 있다."""
    repository = CollectRunRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_service, "_new_http_client", _mock_client_factory(handler))

    run_id = str(uuid4())
    await repository.accept(
        run_id=run_id,
        job_connection_id=1,
        source_path="/f-0.csv",
        output_prefix=f"s3://ardp/job/1/3/{run_id}/",
        callback_url=_callback(run_id),
    )
    claimed = await repository.claim_one(job_connection_id=1, worker_id="seed")
    assert claimed is not None
    await repository.mark_failed(
        run_id, code=CollectErrorCode.SOURCE_NOT_FOUND, message="원본을 찾지 못했다"
    )

    dispatched = await CollectRunner(pool, report_settings).report_once()
    assert dispatched == 1

    (body,) = sent
    assert body["status"] == "FAILED"
    assert json.loads(body["status_msg"]) == {
        "error_code": "source_not_found",
        "error": "원본을 찾지 못했다",
    }
    assert body["output_uri"] is None
    assert body["component_version"] == pkg_version("ardp-connector-v2")
