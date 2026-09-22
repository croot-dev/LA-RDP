"""수집 run 의 SQL. 값은 언제나 $n 이다."""

from __future__ import annotations

import json
from typing import Any, Literal

import asyncpg

from src.domain import CollectRun, RunReport
from src.enums import CollectErrorCode, ItemStatus
from src.errors import JobConnectionUnavailable

#: 접수의 결과 4가지다. 부르는 쪽은 넷 다 202 로 답한다 (설계문서 0002 8장).
AcceptOutcome = Literal["queued", "already", "requeued", "resend"]

#: 접수는 행을 잠근 채 상태를 보고 갈래를 정한다. 같은 run_id 가 동시에 두 번 와도
#: 한쪽이 끝난 뒤 다른 쪽이 그 결과를 본다.
_STATUS_FOR_UPDATE = "SELECT status FROM ardp.con_collect_runs WHERE run_id = $1::uuid FOR UPDATE"

_INSERT = """
INSERT INTO ardp.con_collect_runs
    (run_id, job_connection_id, source_path, output_prefix, callback_url)
VALUES ($1::uuid, $2, $3, $4, $5)
"""

#: 오케스트레이터가 재시도를 만들어 다시 보낸 것이다. 처음 온 것과 같은 상태로 되돌린다.
_REQUEUE = """
UPDATE ardp.con_collect_runs
   SET status = 'queued',
       retry_count = 0,
       next_attempt_at = now(),
       claimed_at = NULL,
       claimed_by = NULL,
       error_code = NULL,
       error = NULL,
       finished_at = NULL,
       reported_at = NULL,
       callback_url = $2
 WHERE run_id = $1::uuid
"""

#: 콜백이 유실되어 다시 온 것이다. 전송하지 않고 보고만 다시 한다.
_RESEND = """
UPDATE ardp.con_collect_runs SET reported_at = NULL, callback_url = $2 WHERE run_id = $1::uuid
"""

#: 선점은 두 문장을 한 트랜잭션에 넣고 곧바로 커밋한다. 파일을 옮기는 동안
#: 트랜잭션을 열어 두면 그 행이 계속 잠겨 있고, 긴 트랜잭션이 autovacuum 을 막는다.
_CLAIM_ONE = """
WITH picked AS (
    SELECT run_id
      FROM ardp.con_collect_runs
     WHERE job_connection_id = $1
       AND status = 'queued'
       AND next_attempt_at <= now()
     ORDER BY created_at, run_id
     LIMIT 1
     FOR UPDATE SKIP LOCKED
)
UPDATE ardp.con_collect_runs r
   SET status = 'running',
       claimed_at = now(),
       claimed_by = $2,
       started_at = coalesce(r.started_at, now())
  FROM picked p
 WHERE r.run_id = p.run_id
RETURNING r.run_id, r.job_connection_id, r.source_path, r.output_prefix, r.retry_count
"""

#: 진행 중인 행만 갱신한다. 조건이 없으면 이미 종료된 행까지 살아 있는 것으로 보인다.
_REFRESH_CLAIMS = """
UPDATE ardp.con_collect_runs SET claimed_at = now()
 WHERE run_id = ANY($1::uuid[]) AND status = 'running'
"""

#: 회수는 갱신 시각만 본다. 디스패처가 살아 있는 워커의 claimed_at 을 주기적으로
#: 갱신하므로, 갱신이 멈춘 것만 여기 걸린다.
_REQUEUE_STALE = """
UPDATE ardp.con_collect_runs
   SET status = 'queued', claimed_at = NULL, claimed_by = NULL
 WHERE status = 'running'
   AND claimed_at < now() - make_interval(mins => $1)
RETURNING run_id
"""

#: `status = 'running'` 가드는 mark_succeeded · mark_failed 와 같은 이유로 필요하다.
#: 회수된 뒤 뒤늦게 온 워커의 갱신이 새 워커의 선점을 되돌리면 안 된다.
_DEFER = """
UPDATE ardp.con_collect_runs
   SET status = 'queued',
       retry_count = retry_count + 1,
       next_attempt_at = now() + make_interval(secs => $2),
       claimed_at = NULL,
       claimed_by = NULL
 WHERE run_id = $1::uuid AND status = 'running'
"""

#: 커넥션 계층에서 실패한 것은 그 행을 시도한 적이 없다는 뜻이다. 재시도 예산을
#: 쓰지 않고 미루기만 한다 (설계문서 0002 6장).
_DEFER_WITHOUT_RETRY = """
UPDATE ardp.con_collect_runs
   SET status = 'queued',
       next_attempt_at = now() + make_interval(secs => $2),
       claimed_at = NULL,
       claimed_by = NULL
 WHERE run_id = $1::uuid AND status = 'running'
"""

#: `status = 'running'` 가드가 없으면 같은 run 을 두 번 끝낼 수 있다. 회수된 워커가
#: 사실 살아 있어서 전송을 마치면 두 워커가 이 문장을 부른다. 늦게 온 쪽이 0행이다.
_MARK_SUCCEEDED = """
UPDATE ardp.con_collect_runs
   SET status = 'succeeded',
       output_uri = $2,
       size_bytes = $3,
       source_hash = $4,
       outputs = $5::jsonb,
       extra = $6::jsonb,
       finished_at = now()
 WHERE run_id = $1::uuid AND status = 'running'
"""

_MARK_FAILED = """
UPDATE ardp.con_collect_runs
   SET status = 'failed',
       error_code = $2,
       error = $3,
       finished_at = now()
 WHERE run_id = $1::uuid AND status = 'running'
"""

#: 커넥션 단위 집계라 파일 수와 무관하게 결과가 몇 줄뿐이다.
_WAITING_BY_CONNECTION = """
SELECT job_connection_id, count(*) AS waiting
  FROM ardp.con_collect_runs
 WHERE status = 'queued' AND next_attempt_at <= now()
 GROUP BY job_connection_id
"""

#: 보고 루프가 한 주기에 보는 것. 부분 인덱스 `collect_runs_unreported` 를 그대로 탄다.
_UNREPORTED = """
SELECT run_id, callback_url, status, output_uri, size_bytes, source_hash, error_code, error,
       source_path, started_at, finished_at, outputs, extra
  FROM ardp.con_collect_runs
 WHERE reported_at IS NULL
   AND status IN ('succeeded', 'failed')
 ORDER BY finished_at
 LIMIT $1
"""

_MARK_REPORTED = "UPDATE ardp.con_collect_runs SET reported_at = now() WHERE run_id = $1::uuid"

_GET = "SELECT * FROM ardp.con_collect_runs WHERE run_id = $1::uuid"

#: 오케스트레이터의 접속 정보 사본이다. 같은 DB 의 같은 `ardp` 스키마에 있어서
#: 우리 풀로 읽는다. 읽기 전용이다. 쓰면 그 표의 소유가 두 곳이 된다 (설계문서 0002 13장).
_FETCH_JOB_CONNECTION = """
SELECT connection_type, config, secret
  FROM ardp.orc_job_connection
 WHERE job_connection_id = $1
"""


def _run_of(row: asyncpg.Record) -> CollectRun:
    return CollectRun(
        run_id=str(row["run_id"]),
        job_connection_id=row["job_connection_id"],
        source_path=row["source_path"],
        output_prefix=row["output_prefix"],
        retry_count=row["retry_count"],
    )


def _report_of(row: asyncpg.Record) -> RunReport:
    return RunReport(
        run_id=str(row["run_id"]),
        callback_url=row["callback_url"],
        state=ItemStatus(row["status"]),
        output_uri=row["output_uri"],
        size_bytes=row["size_bytes"],
        source_hash=row["source_hash"],
        error_code=row["error_code"],
        error=row["error"],
        source_path=row["source_path"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        outputs=json.loads(row["outputs"]) if row["outputs"] else None,
        extra=json.loads(row["extra"]) if row["extra"] else None,
    )


class CollectRunRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def accept(
        self,
        *,
        run_id: str,
        job_connection_id: int,
        source_path: str,
        output_prefix: str,
        callback_url: str,
    ) -> AcceptOutcome:
        """run_id 로 상태를 보고 4가지 중 하나를 한다 (설계문서 0002 8장).

        같은 run_id 가 동시에 두 번 오면 한쪽의 INSERT 가 유니크 위반으로 진다.
        그때는 이미 접수된 것이므로 `already` 다.
        """
        async with self._pool.acquire() as conn, conn.transaction():
            row = await conn.fetchrow(_STATUS_FOR_UPDATE, run_id)
            if row is None:
                try:
                    await conn.execute(
                        _INSERT, run_id, job_connection_id, source_path, output_prefix, callback_url
                    )
                except asyncpg.UniqueViolationError:
                    return "already"
                return "queued"

            status = ItemStatus(row["status"])
            if status is ItemStatus.FAILED:
                await conn.execute(_REQUEUE, run_id, callback_url)
                return "requeued"
            if status is ItemStatus.SUCCEEDED:
                await conn.execute(_RESEND, run_id, callback_url)
                return "resend"
            return "already"

    async def claim_one(self, *, job_connection_id: int, worker_id: str) -> CollectRun | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_CLAIM_ONE, job_connection_id, worker_id)
        return _run_of(row) if row else None

    async def mark_succeeded(
        self,
        run_id: str,
        *,
        output_uri: str,
        size_bytes: int,
        source_hash: str,
        outputs: list[dict[str, object]] | None = None,
        extra: dict[str, object] | None = None,
    ) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(
                _MARK_SUCCEEDED,
                run_id,
                output_uri,
                size_bytes,
                source_hash,
                json.dumps(outputs) if outputs is not None else None,
                json.dumps(extra) if extra is not None else None,
            )

    async def mark_failed(self, run_id: str, *, code: CollectErrorCode, message: str) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(_MARK_FAILED, run_id, str(code), message)

    async def defer(self, run_id: str, *, delay_seconds: int, count_retry: bool = True) -> None:
        """다시 하기로 하고 미룬다. `count_retry` 가 거짓이면 재시도 예산을 안 쓴다."""
        sql = _DEFER if count_retry else _DEFER_WITHOUT_RETRY
        async with self._pool.acquire() as conn:
            await conn.execute(sql, run_id, delay_seconds)

    async def refresh_claims(self, run_ids: list[str]) -> None:
        if not run_ids:
            return
        async with self._pool.acquire() as conn:
            await conn.execute(_REFRESH_CLAIMS, run_ids)

    async def requeue_stale(self, *, older_than_minutes: int) -> int:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_REQUEUE_STALE, older_than_minutes)
        return len(rows)

    async def waiting_by_connection(self) -> dict[int, int]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_WAITING_BY_CONNECTION)
        return {row["job_connection_id"]: row["waiting"] for row in rows}

    async def unreported(self, *, limit: int) -> list[RunReport]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_UNREPORTED, limit)
        return [_report_of(row) for row in rows]

    async def mark_reported(self, run_id: str) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(_MARK_REPORTED, run_id)

    async def get(self, run_id: str) -> dict[str, Any] | None:
        """행 하나를 그대로 돌려준다. 테스트와 demo 가 눈으로 확인하는 자리다."""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, run_id)
        return dict(row) if row else None

    async def fetch_connection(
        self, job_connection_id: int
    ) -> tuple[str, dict[str, Any], str | None] | None:
        """접속 정보 사본을 읽는다. 행이 없으면 None 이고, 조회 자체가 실패하면 예외다.

        둘을 나누는 이유는 HTTP 코드가 다르기 때문이다. 없으면 400 이고 못 읽으면
        503 이다 (`errors.JobConnectionUnavailable`).
        """
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(_FETCH_JOB_CONNECTION, job_connection_id)
        except (asyncpg.PostgresError, OSError, TimeoutError) as exc:
            raise JobConnectionUnavailable(
                f"접속 정보 사본을 조회하지 못했다: {type(exc).__name__}: {exc}"
            ) from exc
        if row is None:
            return None

        config = json.loads(row["config"]) if isinstance(row["config"], str) else row["config"]
        return row["connection_type"], config, row["secret"]
