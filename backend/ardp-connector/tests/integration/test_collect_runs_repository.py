"""수집 run 저장소. 접수의 4갈래와 선점을 실제 Postgres 로 확인한다.

FOR UPDATE SKIP LOCKED 로 워커 여러 개가 같은 run 을 두 번 선점하지 않는다는
것은 실제로 동시에 실행해 봐야 알 수 있다.
"""

from __future__ import annotations

import asyncio
import json
from uuid import uuid4

import pytest

from src.enums import CollectErrorCode, ItemStatus
from src.errors import JobConnectionUnavailable
from src.repositories.collect_runs import CollectRunRepository

pytestmark = pytest.mark.asyncio


def _callback(run_id: str) -> str:
    return f"http://orchestrator.test/callback/{run_id}?t=token"


async def _accept(repo: CollectRunRepository, *, job_connection_id: int, run_id: str | None = None):
    run_id = run_id or str(uuid4())
    outcome = await repo.accept(
        run_id=run_id,
        job_connection_id=job_connection_id,
        source_path=f"/{run_id[:8]}.csv",
        output_prefix=f"s3://ardp/job/1/3/{run_id}/",
        callback_url=_callback(run_id),
    )
    return run_id, outcome


async def _register(pool, *, connection_type: str = "ftp", config: dict | None = None) -> int:
    async with pool.acquire() as conn:
        found: int = await conn.fetchval(
            "INSERT INTO ardp.orc_job_connection "
            "(job_id, role, connection_nm, connection_type, config, secret) "
            "VALUES (1, 'source', 'test', $1, $2::jsonb, NULL) RETURNING job_connection_id",
            connection_type,
            json.dumps(config or {}),
        )
    return found


# ── 접수 ────────────────────────────────────────────────────────────
async def test_a_new_run_is_queued(pool):
    repo = CollectRunRepository(pool)

    run_id, outcome = await _accept(repo, job_connection_id=1)

    assert outcome == "queued"
    row = await repo.get(run_id)
    assert row is not None
    assert row["status"] == ItemStatus.QUEUED
    assert row["callback_url"] == _callback(run_id)
    assert row["output_uri"] is None, "아직 안 옮겼는데 산출물 위치가 있다"


async def test_a_run_that_is_already_waiting_is_left_alone(pool):
    """같은 run 이 다시 와도 행이 하나이고 아무것도 바뀌지 않는다."""
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    before = await repo.get(run_id)

    _, outcome = await _accept(repo, job_connection_id=1, run_id=run_id)

    assert outcome == "already"
    assert await repo.get(run_id) == before


async def test_a_running_run_is_left_alone(pool):
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None and claimed.run_id == run_id

    _, outcome = await _accept(repo, job_connection_id=1, run_id=run_id)

    assert outcome == "already"
    row = await repo.get(run_id)
    assert row is not None and row["status"] == ItemStatus.RUNNING


async def test_a_failed_run_is_requeued_from_scratch(pool):
    """오케스트레이터가 재시도를 만들어 다시 보낸 것이다. 처음 온 것과 같아야 한다."""
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None
    await repo.mark_failed(run_id, code=CollectErrorCode.AUTH_FAILED, message="530")
    await repo.mark_reported(run_id)

    _, outcome = await _accept(repo, job_connection_id=1, run_id=run_id)

    assert outcome == "requeued"
    row = await repo.get(run_id)
    assert row is not None
    assert row["status"] == ItemStatus.QUEUED
    assert row["retry_count"] == 0
    assert row["error_code"] is None
    assert row["reported_at"] is None
    assert row["finished_at"] is None
    # 다시 선점할 수 있어야 한다. 그러지 않으면 재제출이 조용히 멈춘다.
    again = await repo.claim_one(job_connection_id=1, worker_id="w2")
    assert again is not None and again.run_id == run_id


async def test_a_succeeded_run_only_resends_the_callback(pool):
    """콜백이 유실되어 다시 온 것이다. 전송하지 않고 보고만 다시 한다."""
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None
    await repo.mark_succeeded(
        run_id, output_uri=claimed.output_prefix + "a.csv", size_bytes=3, source_hash="sha256:x"
    )
    await repo.mark_reported(run_id)

    _, outcome = await _accept(repo, job_connection_id=1, run_id=run_id)

    assert outcome == "resend"
    row = await repo.get(run_id)
    assert row is not None
    assert row["status"] == ItemStatus.SUCCEEDED, "성공한 run 을 다시 큐에 넣었다"
    assert row["reported_at"] is None
    assert row["output_uri"] == claimed.output_prefix + "a.csv"
    assert await repo.claim_one(job_connection_id=1, worker_id="w2") is None, "전송이 다시 잡혔다"
    (report,) = await repo.unreported(limit=10)
    assert report.run_id == run_id


async def test_mark_succeeded_stores_outputs_for_unreported(pool):
    """outputs 를 저장하면 unreported 가 그 목록과 source_path·시각을 그대로 돌려준다."""
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None
    outputs = [
        {
            "uri": claimed.output_prefix + "a.csv",
            "name": "a.csv",
            "bytes": 3,
            "sha256": "sha256:x",
            "role": "primary",
        }
    ]
    await repo.mark_succeeded(
        run_id,
        output_uri=claimed.output_prefix + "a.csv",
        size_bytes=3,
        source_hash="sha256:x",
        outputs=outputs,
    )

    (report,) = await repo.unreported(limit=10)

    assert report.outputs == outputs
    assert report.source_path == claimed.source_path
    assert report.started_at is not None
    assert report.finished_at is not None


async def test_mark_succeeded_stores_multiple_outputs_in_order(pool):
    """outputs 3행도 jsonb 왕복에서 순서와 role 이 그대로 보존된다.

    지금까지의 왕복 검사는 outputs 1행뿐이었다. Jira 처럼 이슈 하나가 파일
    여럿이 되는 경로에서 `outputs = $5::jsonb` 가 실제로 여러 행을 실어 나르는지
    아무도 확인한 적이 없었다.
    """
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None
    outputs = [
        {
            "uri": claimed.output_prefix + "raw/x.json",
            "name": "raw/x.json",
            "bytes": 17,
            "sha256": "sha256:a",
            "role": "artifact",
        },
        {
            "uri": claimed.output_prefix + "files/a.png",
            "name": "files/a.png",
            "bytes": 15,
            "sha256": "sha256:b",
            "role": "artifact",
        },
        {
            "uri": claimed.output_prefix + "issue.md",
            "name": "issue.md",
            "bytes": 26,
            "sha256": "sha256:c",
            "role": "primary",
        },
    ]
    await repo.mark_succeeded(
        run_id,
        output_uri=claimed.output_prefix + "issue.md",
        size_bytes=sum(o["bytes"] for o in outputs),
        source_hash="sha256:c",
        outputs=outputs,
    )

    (report,) = await repo.unreported(limit=10)

    assert report.outputs == outputs


async def test_mark_succeeded_stores_extra_for_unreported(pool):
    """extra 를 저장하면 unreported 가 jsonb 왕복 그대로 돌려준다 (schema/009)."""
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None
    extra = {
        "jira": {
            "skipped_attachments": [
                {"name": "big.zip", "bytes": 20971520, "reason": "size", "url": "https://x/a"}
            ],
            "comments_truncated": True,
        }
    }
    await repo.mark_succeeded(
        run_id,
        output_uri=claimed.output_prefix + "issue.md",
        size_bytes=3,
        source_hash="sha256:x",
        extra=extra,
    )

    (report,) = await repo.unreported(limit=10)

    assert report.extra == extra


async def test_mark_succeeded_without_extra_leaves_it_none(pool):
    """FTP·PostgreSQL 처럼 extra 를 안 주면 `None` 으로 남는다."""
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None
    await repo.mark_succeeded(
        run_id, output_uri=claimed.output_prefix + "a.csv", size_bytes=3, source_hash="sha256:x"
    )

    (report,) = await repo.unreported(limit=10)

    assert report.extra is None


async def test_mark_succeeded_without_outputs_leaves_it_none(pool):
    """008 이전 방식으로 끝난 run 은 outputs 가 None 으로 남는다."""
    repo = CollectRunRepository(pool)
    run_id, _ = await _accept(repo, job_connection_id=1)
    claimed = await repo.claim_one(job_connection_id=1, worker_id="w")
    assert claimed is not None
    await repo.mark_succeeded(
        run_id, output_uri=claimed.output_prefix + "a.csv", size_bytes=3, source_hash="sha256:x"
    )

    (report,) = await repo.unreported(limit=10)

    assert report.outputs is None


# ── 선점 ────────────────────────────────────────────────────────────
async def test_two_workers_never_claim_the_same_run(pool):
    repo = CollectRunRepository(pool)
    for _ in range(20):
        await _accept(repo, job_connection_id=1)

    claimed = await asyncio.gather(
        *[repo.claim_one(job_connection_id=1, worker_id=f"w{i}") for i in range(20)]
    )
    ids = [c.run_id for c in claimed if c is not None]

    assert len(ids) == 20
    assert len(set(ids)) == 20, "같은 run 을 두 워커가 선점했다"


async def test_claiming_never_returns_another_connections_run(pool):
    repo = CollectRunRepository(pool)
    mine, _ = await _accept(repo, job_connection_id=1)
    await _accept(repo, job_connection_id=2)

    first = await repo.claim_one(job_connection_id=1, worker_id="w")
    second = await repo.claim_one(job_connection_id=1, worker_id="w")

    assert first is not None and first.run_id == mine
    assert second is None
    assert await repo.waiting_by_connection() == {2: 1}


# ── 접속 정보 사본 ──────────────────────────────────────────────────
async def test_fetch_connection_reads_the_orchestrator_copy(pool):
    repo = CollectRunRepository(pool)
    job_connection_id = await _register(pool, config={"host": "h", "port": 21})

    found = await repo.fetch_connection(job_connection_id)

    assert found == ("ftp", {"host": "h", "port": 21}, None)


async def test_fetch_connection_returns_none_for_an_unknown_id(pool):
    """없는 것과 못 읽는 것은 다른 사건이다. 없으면 None 이다."""
    repo = CollectRunRepository(pool)

    assert await repo.fetch_connection(99999) is None


async def test_fetch_connection_raises_when_the_table_is_missing(pool):
    """오케스트레이터 migrate 가 안 돌았으면 400 이 아니라 503 이어야 한다.

    None 을 돌려주면 접수가 400 을 내고, 오케스트레이터는 그 배치를 통째로 영구
    실패로 닫는다 (루트 설계문서 0001 의 설계에서 막아야 하는 것 1번).
    """
    repo = CollectRunRepository(pool)
    async with pool.acquire() as conn:
        await conn.execute("DROP TABLE ardp.orc_job_connection")

    with pytest.raises(JobConnectionUnavailable):
        await repo.fetch_connection(1)
