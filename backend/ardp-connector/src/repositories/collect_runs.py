"""수집 run 의 접수, 선점, 상태 기록, 보고 조회 SQL 을 실행한다. 값은 모두 `$n` 파라미터로 넘긴다.

run_id 상태별 접수 처리의 근거는 `docs/design/0002-collection.md` 의 `접수의 4갈래` 절에 있다.
"""

from __future__ import annotations

import json
from typing import Any, Literal

import asyncpg

from src.domain import CollectRun, RunReport
from src.enums import CollectErrorCode, ItemStatus
from src.errors import JobConnectionUnavailable

#: `accept` 의 결과 4가지다. `/main/execute` 는 어느 결과든 202 로 응답한다.
AcceptOutcome = Literal["queued", "already", "requeued", "resend"]

#: 기존 행을 잠근 채 상태를 읽는다. 같은 run_id 접수가 동시에 오면 한쪽 트랜잭션이 끝난 뒤
#: 다른 쪽이 바뀐 상태를 읽는다.
_STATUS_FOR_UPDATE = "SELECT status FROM ardp.con_collect_runs WHERE run_id = $1::uuid FOR UPDATE"

_INSERT = """
INSERT INTO ardp.con_collect_runs
    (run_id, job_connection_id, source_path, output_prefix, callback_url)
VALUES ($1::uuid, $2, $3, $4, $5)
"""

#: failed 로 끝난 run 이 다시 접수되면 오케스트레이터의 재시도로 보고 처음 접수한 상태로 되돌린다.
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

#: succeeded 로 끝난 run 이 다시 접수되면 콜백 유실로 보고, 전송 없이 보고만 다시 하도록 표시한다.
_RESEND = """
UPDATE ardp.con_collect_runs SET reported_at = NULL, callback_url = $2 WHERE run_id = $1::uuid
"""

#: 선택(`FOR UPDATE SKIP LOCKED`)과 갱신을 한 문장으로 실행해 바로 커밋한다. 전송하는 동안
#: 트랜잭션을 열어 두면 행 잠금이 유지되고 긴 트랜잭션이 autovacuum 을 막기 때문이다.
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

#: running 인 행만 갱신한다. 조건이 없으면 이미 종료된 행의 `claimed_at` 까지 바뀐다.
_REFRESH_CLAIMS = """
UPDATE ardp.con_collect_runs SET claimed_at = now()
 WHERE run_id = ANY($1::uuid[]) AND status = 'running'
"""

#: `claimed_at` 이 기한보다 오래된 running 행을 대기로 되돌린다. 디스패처는 최근 바이트를 기록한
#: run 의 `claimed_at` 만 갱신하므로 진행이 멈춘 run 만 회수된다.
_REQUEUE_STALE = """
UPDATE ardp.con_collect_runs
   SET status = 'queued', claimed_at = NULL, claimed_by = NULL
 WHERE status = 'running'
   AND claimed_at < now() - make_interval(mins => $1)
RETURNING run_id
"""

#: `status = 'running'` 조건으로, 이미 succeeded·failed 로 끝났거나 회수되어 queued 로 돌아간
#: run 은 바꾸지 않는다.
_DEFER = """
UPDATE ardp.con_collect_runs
   SET status = 'queued',
       retry_count = retry_count + 1,
       next_attempt_at = now() + make_interval(secs => $2),
       claimed_at = NULL,
       claimed_by = NULL
 WHERE run_id = $1::uuid AND status = 'running'
"""

#: 커넥션 단계에서 실패한 run 은 전송을 시도하지 않은 것이므로, 재시도 횟수를 차감하지 않고
#: 대기 상태로 되돌린다.
_DEFER_WITHOUT_RETRY = """
UPDATE ardp.con_collect_runs
   SET status = 'queued',
       next_attempt_at = now() + make_interval(secs => $2),
       claimed_at = NULL,
       claimed_by = NULL
 WHERE run_id = $1::uuid AND status = 'running'
"""

#: `status = 'running'` 조건으로 같은 run 을 두 번 끝내지 않는다. 회수된 워커가 실제로는 살아 있어
#: 두 워커가 모두 전송을 마치면, 나중에 실행한 쪽은 0행을 갱신한다.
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

#: 지금 선점할 수 있는 대기 run 수를 커넥션별로 센다. 결과 행 수는 커넥션 수만큼이다.
_WAITING_BY_CONNECTION = """
SELECT job_connection_id, count(*) AS waiting
  FROM ardp.con_collect_runs
 WHERE status = 'queued' AND next_attempt_at <= now()
 GROUP BY job_connection_id
"""

#: 보고 루프가 한 주기에 보낼 종료 run 을 조회한다. 부분 인덱스 `con_collect_runs_unreported` 를
#: 쓴다.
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

#: 오케스트레이터가 소유한 접속 정보 사본을 같은 DB 의 커넥터 커넥션 풀로 읽는다. 테이블 소유자가
#: 오케스트레이터이므로 읽기만 한다.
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
        """run_id 의 상태에 따라 신규 접수, 재접수, 보고 재전송, 무시 중 하나를 처리한다.

        같은 새 run_id 가 동시에 오면 한쪽 INSERT 가 유니크 위반으로 실패하고, 그쪽은 `already` 를
        반환한다.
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
        """run 을 나중에 다시 시도하도록 대기 상태로 되돌린다.

        `count_retry` 가 거짓이면 재시도 횟수를 차감하지 않는다.
        """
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
        """run 행 전체를 dict 로 반환한다. 테스트와 demo 가 결과를 확인할 때 쓴다."""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, run_id)
        return dict(row) if row else None

    async def fetch_connection(
        self, job_connection_id: int
    ) -> tuple[str, dict[str, Any], str | None] | None:
        """접속 정보 사본을 읽는다.

        행이 없으면 None 을, 조회가 실패하면 `JobConnectionUnavailable` 을 낸다.


        두 경우를 나누는 이유는 `/main/execute` 의 응답이 각각 400 과 503 으로 다르기 때문이다.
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
