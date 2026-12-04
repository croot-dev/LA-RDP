"""완료 보고. run 마다 자기 주소로 1번 나가고, 실패해도 묻히지 않는지 본다."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import version as pkg_version
from uuid import uuid4

import httpx

from src.domain import RunReport
from src.enums import CollectErrorCode, ItemStatus
from src.repositories.collect_runs import CollectRunRepository
from src.services.collect import CollectRunner
from src.services.collect import reporting as collect_reporting
from src.services.collect.reporting import callback_payload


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
                    "SELECT reported_at FROM ardp.con_collect_runs WHERE run_id = $1::uuid", run_id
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


# ── 콜백 ────────────────────────────────────────────────────────────
async def test_a_finished_run_is_sent_to_its_own_callback(pool, settings, monkeypatch):
    """종료된 run 이 자기 `callback_url` 로 계약 모양 그대로 나간다."""
    repository = CollectRunRepository(pool)
    sent: list[tuple[str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append((str(request.url), json.loads(request.content)))
        return httpx.Response(200)

    monkeypatch.setattr(collect_reporting, "_new_http_client", _mock_client_factory(handler))
    (run_id,) = await _seed_succeeded(repository, count=1)

    runner = CollectRunner(pool, settings)
    dispatched = await runner.report_once()

    assert len(sent) == 1, "콜백이 실제로 나갔는지부터 본다"
    assert dispatched == 1
    url, body = sent[0]
    assert url == _callback(run_id)
    assert body["status"] == "COMPLETED"
    info = json.loads(body["status_msg"])
    assert info["outputs"] == [
        {
            "uri": f"s3://ardp/job/1/3/{run_id}/f-0.csv",
            "name": "f-0.csv",
            "bytes": 10,
            "sha256": "sha256:x",
            "role": "primary",
        }
    ]
    assert info["inputs"] == [{"uri": "/f-0.csv"}]
    assert info["source_hash"] == "sha256:x"
    assert info["size_bytes"] == 10
    # 실제로 쓴 s3:// 위치 그대로다. 오케스트레이터가 자기가 준 프리픽스 하위인지 본다.
    assert body["output_uri"] == f"s3://ardp/job/1/3/{run_id}/f-0.csv"
    assert body["component_version"] == pkg_version("ardp-connector")

    (reported_at,) = await _reported_ats(pool, [run_id])
    assert reported_at is not None


async def test_each_run_goes_to_a_different_address(pool, settings, monkeypatch):
    """묶어 보내지 않는다. 주소가 run 마다 다르다."""
    repository = CollectRunRepository(pool)
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200)

    monkeypatch.setattr(collect_reporting, "_new_http_client", _mock_client_factory(handler))
    run_ids = await _seed_succeeded(repository, count=3)

    dispatched = await CollectRunner(pool, settings).report_once()

    assert dispatched == 3
    assert sorted(urls) == sorted(_callback(run_id) for run_id in run_ids)


async def test_a_failed_callback_is_retried_next_time(pool, settings, monkeypatch):
    """2xx 를 못 받으면 reported_at 을 안 채운다. 다음 주기에 다시 잡힌다."""
    repository = CollectRunRepository(pool)
    sent: list[dict] = []
    statuses = iter([500])

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(next(statuses, 200))

    monkeypatch.setattr(collect_reporting, "_new_http_client", _mock_client_factory(handler))
    (run_id,) = await _seed_succeeded(repository, count=1)
    runner = CollectRunner(pool, settings)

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


async def test_a_cycle_sends_at_most_the_batch_size(pool, settings, monkeypatch):
    """한 주기에 보내는 수에 상한이 있다. 상한이 한 주기의 길이를 정한다."""
    repository = CollectRunRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_reporting, "_new_http_client", _mock_client_factory(handler))
    run_ids = await _seed_succeeded(repository, count=7)
    runner = CollectRunner(pool, settings.model_copy(update={"collect_report_batch_size": 3}))

    assert [await runner.report_once() for _ in range(3)] == [3, 3, 1]
    assert await runner.report_once() == 0
    assert len(sent) == 7
    assert all(at is not None for at in await _reported_ats(pool, run_ids))


# ── 회복 ────────────────────────────────────────────────────────────
async def test_a_connection_failure_does_not_stop_the_others(pool, settings, monkeypatch):
    """한 주소에 닿지 못해도 나머지 run 의 보고는 나간다."""
    repository = CollectRunRepository(pool)
    dead, alive = await _seed_succeeded(repository, count=2)
    delivered: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if dead in str(request.url):
            raise httpx.ConnectError("연결이 안 된다", request=request)
        delivered.append(str(request.url))
        return httpx.Response(200)

    monkeypatch.setattr(collect_reporting, "_new_http_client", _mock_client_factory(handler))

    dispatched = await CollectRunner(pool, settings).report_once()

    assert dispatched == 1
    assert delivered == [_callback(alive)]
    dead_at, alive_at = await _reported_ats(pool, [dead, alive])
    assert dead_at is None, "연결 자체가 안 됐으니 보낸 것으로 치면 안 된다"
    assert alive_at is not None


async def test_a_failed_run_reports_its_error(pool, settings, monkeypatch):
    """실패한 run 은 FAILED 와 사유를 싣고, 산출물 위치는 비어 있다."""
    repository = CollectRunRepository(pool)
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200)

    monkeypatch.setattr(collect_reporting, "_new_http_client", _mock_client_factory(handler))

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

    dispatched = await CollectRunner(pool, settings).report_once()
    assert dispatched == 1

    (body,) = sent
    assert body["status"] == "FAILED"
    assert json.loads(body["status_msg"]) == {
        "error_code": "source_not_found",
        "error": "원본을 찾지 못했다",
    }
    assert body["output_uri"] is None
    assert body["component_version"] == pkg_version("ardp-connector")


# ── LINEAGE_INFO ────────────────────────────────────────────────────
def test_the_callback_carries_lineage_info() -> None:
    """성공 콜백의 status_msg 는 계약의 LINEAGE_INFO 다 (설계서 5.2)."""
    report = RunReport(
        run_id="r1",
        callback_url="http://orchestrator.test:3071/callback/r1?t=x",
        state=ItemStatus.SUCCEEDED,
        output_uri="s3://ardp/job/7/ardp-connector/r1/issue.md",
        size_bytes=226304,
        source_hash="sha256:aa",
        error_code=None,
        error=None,
        source_path="XM-1452",
        started_at=datetime(2026, 9, 21, 14, 0, tzinfo=UTC),
        finished_at=datetime(2026, 9, 21, 14, 2, tzinfo=UTC),
        outputs=[
            {
                "uri": "s3://ardp/job/7/ardp-connector/r1/issue.md",
                "name": "issue.md",
                "bytes": 4812,
                "sha256": "sha256:aa",
                "role": "primary",
            },
            {
                "uri": "s3://ardp/job/7/ardp-connector/r1/files/shot.png",
                "name": "files/shot.png",
                "bytes": 221492,
                "sha256": "sha256:bb",
                "role": "artifact",
            },
        ],
    )

    payload = callback_payload(report, "0.1.0")
    info = json.loads(payload["status_msg"])

    assert payload["output_uri"] == info["outputs"][0]["uri"], "최상위와 primary 가 다르다"
    assert [o["role"] for o in info["outputs"]] == ["primary", "artifact"]
    assert info["inputs"] == [{"uri": "XM-1452"}], "모르는 것을 채웠다"
    assert [s["name"] for s in info["steps"]] == ["collect"]
    assert info["steps"][0]["outputs"] == ["issue.md", "files/shot.png"]
    assert info["source_hash"] == "sha256:aa"
    assert info["size_bytes"] == 226304, "오케스트레이터의 size_of 가 읽는 키다 (설계서 5.3)"


def test_the_callback_carries_jira_extra_at_the_top_level() -> None:
    """report.extra 의 jira 키가 status_msg 최상위에 얹혀야 governance 가 읽는다."""
    report = RunReport(
        run_id="r3",
        callback_url="http://orchestrator.test:3071/callback/r3?t=x",
        state=ItemStatus.SUCCEEDED,
        output_uri="s3://ardp/job/7/ardp-connector/r3/issue.md",
        size_bytes=100,
        source_hash="sha256:dd",
        error_code=None,
        error=None,
        source_path="XM-9",
        outputs=[
            {
                "uri": "s3://ardp/job/7/ardp-connector/r3/issue.md",
                "name": "issue.md",
                "bytes": 100,
                "sha256": "sha256:dd",
                "role": "primary",
            }
        ],
        extra={
            "jira": {
                "skipped_attachments": [
                    {"name": "big.zip", "bytes": 20971520, "reason": "size", "url": "https://x/a"}
                ],
                "comments_truncated": True,
            }
        },
    )

    info = json.loads(callback_payload(report, "0.1.0")["status_msg"])

    assert info["jira"] == {
        "skipped_attachments": [
            {"name": "big.zip", "bytes": 20971520, "reason": "size", "url": "https://x/a"}
        ],
        "comments_truncated": True,
    }
    assert info["outputs"][0]["uri"] == report.output_uri, "기존 키가 밀려나지 않았다"


def test_a_run_without_outputs_still_reports() -> None:
    """008 이전에 끝난 run 이다. outputs 가 없어도 콜백이 나가야 한다."""
    report = RunReport(
        run_id="r2",
        callback_url="http://orchestrator.test:3071/callback/r2?t=x",
        state=ItemStatus.SUCCEEDED,
        output_uri="s3://ardp/job/7/ardp-connector/r2/a.pdf",
        size_bytes=10,
        source_hash="sha256:cc",
        error_code=None,
        error=None,
        source_path="/upload/a.pdf",
        started_at=None,
        finished_at=None,
        outputs=None,
    )

    info = json.loads(callback_payload(report, "0.1.0")["status_msg"])
    assert info["outputs"] == [
        {
            "uri": "s3://ardp/job/7/ardp-connector/r2/a.pdf",
            "name": "a.pdf",
            "bytes": 10,
            "sha256": "sha256:cc",
            "role": "primary",
        }
    ]
