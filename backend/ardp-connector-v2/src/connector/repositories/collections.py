"""수집의 SQL. 값은 언제나 $n 이다."""

from __future__ import annotations

import json
from typing import Any

import asyncpg

from connector.domain import Collection, CollectionItem, ItemReport, NewItem
from connector.enums import CollectErrorCode, CollectionStatus, ItemStatus

_INSERT_COLLECTION = """
INSERT INTO ardp.collections (job_connection_ref, source_path, callback_url, status)
VALUES ($1, $2, $3, $4)
RETURNING collection_id
"""

#: 상한이 1000 이라 COPY 가 필요 없다. UNNEST 로 배열 세 개를 펼쳐 한 번에 넣는다.
#: `ON CONFLICT DO NOTHING` 이 같은 요청의 재전송을 흡수한다. 응답이 중간에
#: 끊겨 부르는 쪽이 다시 보내도 티켓이 두 벌 생기지 않는다.
_INSERT_ITEMS = """
INSERT INTO ardp.collection_items (collection_id, file_ref, source_path, output_uri)
SELECT $1, f, s, o
  FROM unnest($2::text[], $3::text[], $4::text[]) AS t(f, s, o)
ON CONFLICT (collection_id, file_ref) DO NOTHING
RETURNING ticket_id
"""

#: **`RETURNING` 이 실제로 들어간 개수를 말한다.** `len(items)` 로 세면 중복
#: 재전송이 섞였을 때 item_count 가 실제 행 수보다 커진다.
_BUMP_ITEM_COUNT = """
UPDATE ardp.collections
SET item_count = item_count + $2, updated_at = now()
WHERE collection_id = $1
"""

#: 선점은 두 문장을 한 트랜잭션에 넣고 곧바로 커밋한다. 파일을 옮기는 동안
#: 트랜잭션을 열어 두면 그 행이 계속 잠겨 있고, 긴 트랜잭션이 autovacuum 을 막는다.
_CLAIM_ONE = """
WITH picked AS (
    SELECT i.ticket_id
      FROM ardp.collection_items i
      JOIN ardp.collections c USING (collection_id)
     WHERE c.job_connection_ref = $1
       AND i.status = 'queued'
       AND i.next_attempt_at <= now()
     ORDER BY i.ticket_id
     LIMIT 1
     FOR UPDATE OF i SKIP LOCKED
)
UPDATE ardp.collection_items i
   SET status = 'running',
       claimed_at = now(),
       claimed_by = $2,
       started_at = coalesce(i.started_at, now())
  FROM picked p
 WHERE i.ticket_id = p.ticket_id
RETURNING i.ticket_id, i.collection_id, i.file_ref, i.source_path,
          i.output_uri, i.retry_count
"""

#: 디스패처가 진행 중인 항목의 claimed_at 을 주기적으로 한 번에 갱신한다.
#: **진행 중인 항목만 갱신한다.** 조건이 없으면 이미 종료된 항목까지 살아
#: 있는 것으로 보인다.
_REFRESH_CLAIMS = """
UPDATE ardp.collection_items SET claimed_at = now()
 WHERE ticket_id = ANY($1) AND status = 'running'
"""

#: 회수는 갱신 시각만 본다. 디스패처가 살아 있는 워커의 claimed_at 을 주기적으로
#: 갱신하므로, 갱신이 멈춘 것만 여기 걸린다.
_REQUEUE_STALE = """
UPDATE ardp.collection_items
   SET status = 'queued', claimed_at = NULL, claimed_by = NULL
 WHERE status = 'running'
   AND claimed_at < now() - make_interval(mins => $1)
RETURNING ticket_id
"""

#: 일시적 오류는 실패가 아니라 나중에 다시 하는 것이다. 대기 시간은 부르는
#: 쪽(디스패처)이 재시도 횟수를 보고 계산해서 넘긴다. 지수 백오프의 정본은
#: 여기가 아니라 그쪽이다.
#:
#: **`status = 'running'` 가드가 mark_succeeded·mark_failed 와 같은 이유로 필요하다.**
#: 갱신이 늦어 requeue_stale 로 회수된 워커가 사실 살아 있어서 뒤늦게 이 문장을
#: 부르면, 그 항목을 이미 다시 집은 워커의 선점을 되돌리고 retry_count 를 한 번 더
#: 올린다. 가드에 걸리면 0행이 되고 그것이 옳은 결과다. 늦게 온 쪽이 밀린다.
_DEFER = """
UPDATE ardp.collection_items
   SET status = 'queued',
       retry_count = retry_count + 1,
       next_attempt_at = now() + make_interval(secs => $2),
       claimed_at = NULL,
       claimed_by = NULL
 WHERE ticket_id = $1 AND status = 'running'
"""

#: **커넥션 계층에서 실패한 것은 그 항목을 시도한 적이 없다는 뜻이다.**
#: 접속 자체가 안 됐으면 대기하던
#: 항목 전부가 같은 이유로 못 간 것이고, 그것들의 재시도 예산을 시도 없이 깎으면
#: 원천이 20초 안 뜨는 것만으로 10만 건이 통째로 failed 가 된다. 미루기만 하고
#: retry_count 는 그대로 둔다. 그 값이 대기 중과 실패를 구분하는 기준이다.
_DEFER_WITHOUT_RETRY = """
UPDATE ardp.collection_items
   SET status = 'queued',
       next_attempt_at = now() + make_interval(secs => $2),
       claimed_at = NULL,
       claimed_by = NULL
 WHERE ticket_id = $1 AND status = 'running'
"""

#: **`status = 'running'` 가드가 없으면 같은 티켓을 두 번 끝낼 수 있다.** 갱신이
#: 늦어 requeue_stale 로 회수된 워커가 사실 살아 있어서 전송을 마치면, 원래
#: 워커와 그 항목을 다시 집은 워커가 둘 다 이 문장을 부른다 (설계문서 0002 6장).
#: 파일을 두 번 쓰는 것은 안전하지만, 가드가 없으면 succeeded_count 가 두 번
#: 오른다. 가드에 걸려 0 행이면 RETURNING 이 아무것도 안 주므로 뒤의 집계
#: UPDATE 도 같이 건너뛴다.
_MARK_SUCCEEDED = """
UPDATE ardp.collection_items
   SET status = 'succeeded',
       output_uri = $2,
       size_bytes = $3,
       source_hash = $4,
       finished_at = now()
 WHERE ticket_id = $1 AND status = 'running'
RETURNING collection_id
"""

_MARK_FAILED = """
UPDATE ardp.collection_items
   SET status = 'failed',
       error_code = $2,
       error = $3,
       finished_at = now()
 WHERE ticket_id = $1 AND status = 'running'
RETURNING collection_id
"""

#: mark_succeeded·mark_failed 가 같은 트랜잭션 안에서 부른다. 나뉘면 사이에서
#: 죽었을 때 GET /collections/{id} 의 건수가 실제 항목 상태와 어긋난다.
_BUMP_SUCCEEDED_COUNT = """
UPDATE ardp.collections
SET succeeded_count = succeeded_count + 1, updated_at = now()
WHERE collection_id = $1
"""
_BUMP_FAILED_COUNT = """
UPDATE ardp.collections
SET failed_count = failed_count + 1, updated_at = now()
WHERE collection_id = $1
"""

#: **이미 running 인 항목은 건드리지 않는다.** 전송 중인 것을 끊으면 오브젝트
#: 스토리지에 잘린 파일이 남는다. 워커가 파일을 다 옮긴 뒤 다음 항목을 집을 때
#: 취소를 확인하고 멈춘다.
_CANCEL = """
UPDATE ardp.collection_items SET status = 'cancelled'
 WHERE collection_id = $1 AND status = 'queued'
RETURNING ticket_id
"""

#: 항목만 바꾸고 요청 행을 그대로 두면 GET /collections/{id} 가 취소된 요청을
#: 계속 running 으로 보여준다. 같은 트랜잭션이어야 둘이 어긋나지 않는다.
#: **running 가드**가 있어야 이미 끝났거나 이미 취소된 요청을 되돌리지 않는다.
_CANCEL_COLLECTION = """
UPDATE ardp.collections SET status = $2, updated_at = now()
 WHERE collection_id = $1 AND status = $3
"""

#: 조회용 목록. 워커가 쓰는 것과 컬럼이 같아 _report_of 를 그대로 쓴다.
_ITEMS_PAGE = """
SELECT ticket_id, file_ref, status, output_uri, size_bytes, source_hash, error_code, error
  FROM ardp.collection_items
 WHERE collection_id = $1
 ORDER BY ticket_id
 OFFSET $2 LIMIT $3
"""

_ITEMS_TOTAL = "SELECT count(*) FROM ardp.collection_items WHERE collection_id = $1"

_UNREPORTED = """
SELECT ticket_id, file_ref, status, output_uri, size_bytes, source_hash, error_code, error
  FROM ardp.collection_items
 WHERE collection_id = $1
   AND reported_at IS NULL
   AND status IN ('succeeded', 'failed', 'cancelled')
 ORDER BY ticket_id
 LIMIT $2
"""

_MARK_REPORTED = "UPDATE ardp.collection_items SET reported_at = now() WHERE ticket_id = ANY($1)"

#: `unreported` 는 컬렉션 하나만 본다. 보고 루프는 한 주기에 여러 컬렉션을 돌아야
#: 하므로, 어떤 컬렉션에 미보고 항목이 있는지 먼저 이 조회로 추린다. `callback_url`
#: 을 같이 실어 보내는 이유는, 그것이 없는 컬렉션은 보낼 곳이 없어 폴링으로만
#: 알리기 때문이다. 그 판단을 위해 `get()` 을 다시 호출하지 않는다.
#: `callback_url` 이 없는 컬렉션은 폴링으로만 알린다. 보고가 없으므로
#: `reported_at` 이 영원히 비어 있고, 거르지 않으면 그 행들이 매 보고 주기마다
#: (기본 5초) 계속 조회된다. 10만 건 시나리오에서는 늘어나기만 하는 상시 부하가 된다.
#: 인덱스(`collection_items_unreported`)의 술어는 `i` 쪽 두 조건 그대로라
#: 그대로 받쳐 준다. 추가한 조건은 조인 상대인 `c` 쪽이다.
_COLLECTIONS_WITH_UNREPORTED = """
SELECT DISTINCT c.collection_id, c.callback_url
  FROM ardp.collection_items i
  JOIN ardp.collections c USING (collection_id)
 WHERE i.reported_at IS NULL
   AND i.status IN ('succeeded', 'failed', 'cancelled')
   AND c.callback_url IS NOT NULL
"""

_REPORTS_BY_FILE_REF = """
SELECT ticket_id, file_ref, status, output_uri, size_bytes, source_hash, error_code, error
  FROM ardp.collection_items
 WHERE file_ref = ANY($1)
"""

_REPORTS_BY_TICKET_ID = """
SELECT ticket_id, file_ref, status, output_uri, size_bytes, source_hash, error_code, error
  FROM ardp.collection_items
 WHERE ticket_id = ANY($1)
"""

#: 커넥션 단위 집계이므로 파일 개수와 무관하게 결과가 몇 줄뿐이다.
_WAITING_BY_CONNECTION = """
SELECT c.job_connection_ref, count(*) AS waiting
  FROM ardp.collection_items i
  JOIN ardp.collections c USING (collection_id)
 WHERE i.status = 'queued' AND i.next_attempt_at <= now()
 GROUP BY c.job_connection_ref
"""

_GET = "SELECT * FROM ardp.collections WHERE collection_id = $1"

#: 이번 마일스톤에서는 우리 테이블을 읽는다. 오케스트레이터의 job 테이블이
#: 아직 없기 때문이다 (설계문서 0002 13장). 그쪽 설계가 나오면 이 상수와
#: fetch_connection 의 파라미터 해석만 바꾼다. 다른 곳은 안 바뀐다.
_FETCH_CONNECTION = """
SELECT connection_type, config, secret
  FROM ardp.connections
 WHERE connection_id = $1
"""


def _item_of(row: asyncpg.Record) -> CollectionItem:
    return CollectionItem(
        ticket_id=row["ticket_id"],
        collection_id=row["collection_id"],
        file_ref=row["file_ref"],
        source_path=row["source_path"],
        output_uri=row["output_uri"],
        retry_count=row["retry_count"],
    )


def _collection_of(row: asyncpg.Record) -> Collection:
    return Collection(
        collection_id=row["collection_id"],
        job_connection_ref=row["job_connection_ref"],
        source_path=row["source_path"],
        callback_url=row["callback_url"],
        status=CollectionStatus(row["status"]),
        item_count=row["item_count"],
        succeeded_count=row["succeeded_count"],
        failed_count=row["failed_count"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _report_of(row: asyncpg.Record) -> ItemReport:
    return ItemReport(
        ticket_id=row["ticket_id"],
        file_ref=row["file_ref"],
        state=ItemStatus(row["status"]),
        output_uri=row["output_uri"],
        size_bytes=row["size_bytes"],
        source_hash=row["source_hash"],
        error_code=row["error_code"],
        error=row["error"],
    )


class CollectionRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def create(
        self,
        *,
        job_connection_ref: str,
        source_path: str,
        callback_url: str | None,
        items: list[NewItem],
    ) -> tuple[int, int, int]:
        """collections 행을 만든 뒤 add_items 를 부른다.

        같은 INSERT 를 두 곳에 복제하지 않는다. 접수 로직의 정본은
        add_items 하나다.
        """
        async with self._pool.acquire() as conn:
            collection_id = await conn.fetchval(
                _INSERT_COLLECTION,
                job_connection_ref,
                source_path,
                callback_url,
                str(CollectionStatus.RUNNING),
            )
        accepted, duplicate = await self.add_items(collection_id, items)
        return collection_id, accepted, duplicate

    async def add_items(self, collection_id: int, items: list[NewItem]) -> tuple[int, int]:
        """기존 요청에 항목을 넣는다. (accepted, duplicate)"""
        if not items:
            return 0, 0

        async with self._pool.acquire() as conn, conn.transaction():
            inserted = await conn.fetch(
                _INSERT_ITEMS,
                collection_id,
                [item.file_ref for item in items],
                [item.source_path for item in items],
                [item.output_uri for item in items],
            )
            accepted = len(inserted)
            # **같은 트랜잭션이어야 한다.** 나뉘면 사이에서 죽었을 때 item_count 가
            # 실제 행 수와 어긋난 채로 남는다.
            if accepted:
                await conn.execute(_BUMP_ITEM_COUNT, collection_id, accepted)

        return accepted, len(items) - accepted

    async def claim_one(self, *, job_connection_ref: str, worker_id: str) -> CollectionItem | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_CLAIM_ONE, job_connection_ref, worker_id)
        return _item_of(row) if row else None

    async def mark_succeeded(
        self, ticket_id: int, *, output_uri: str, size_bytes: int, source_hash: str
    ) -> None:
        async with self._pool.acquire() as conn, conn.transaction():
            collection_id = await conn.fetchval(
                _MARK_SUCCEEDED, ticket_id, output_uri, size_bytes, source_hash
            )
            if collection_id is not None:
                await conn.execute(_BUMP_SUCCEEDED_COUNT, collection_id)

    async def mark_failed(self, ticket_id: int, *, code: CollectErrorCode, message: str) -> None:
        async with self._pool.acquire() as conn, conn.transaction():
            collection_id = await conn.fetchval(_MARK_FAILED, ticket_id, str(code), message)
            if collection_id is not None:
                await conn.execute(_BUMP_FAILED_COUNT, collection_id)

    async def defer(self, ticket_id: int, *, delay_seconds: int, count_retry: bool = True) -> None:
        """다시 하기로 하고 미룬다. `count_retry` 가 거짓이면 재시도 예산을 안 쓴다.

        플래그로 SQL 을 고르는 것은 `ConnectionRepository.update` 의
        `keep_secret` 과 같은 형태다. 두 문장이 한 줄만 다르고 호출하는 자리가
        하나뿐이라, 메서드를 둘로 나누면 어느 쪽이 기본인지를 호출하는 쪽마다
        다시 정하게 된다.
        """
        sql = _DEFER if count_retry else _DEFER_WITHOUT_RETRY
        async with self._pool.acquire() as conn:
            await conn.execute(sql, ticket_id, delay_seconds)

    async def refresh_claims(self, ticket_ids: list[int]) -> None:
        if not ticket_ids:
            return
        async with self._pool.acquire() as conn:
            await conn.execute(_REFRESH_CLAIMS, ticket_ids)

    async def requeue_stale(self, *, older_than_minutes: int) -> int:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_REQUEUE_STALE, older_than_minutes)
        return len(rows)

    async def waiting_by_connection(self) -> dict[str, int]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_WAITING_BY_CONNECTION)
        return {row["job_connection_ref"]: row["waiting"] for row in rows}

    async def cancel(self, collection_id: int) -> int:
        """대기 항목을 cancelled 로 바꾸고 요청 자체도 cancelled 로 적는다.

        **한 트랜잭션이어야 한다.** 나뉘면 사이에서 죽었을 때 항목은 취소인데
        요청은 running 인 상태가 남고, 조회가 그것을 진행 중으로 보여준다.

        이미 running 인 항목은 건드리지 않는다. 전송 중인 것을 끊으면
        오브젝트 스토리지에 잘린 파일이 남는다 (설계문서 0002 6장).
        """
        async with self._pool.acquire() as conn, conn.transaction():
            rows = await conn.fetch(_CANCEL, collection_id)
            await conn.execute(
                _CANCEL_COLLECTION,
                collection_id,
                str(CollectionStatus.CANCELLED),
                str(CollectionStatus.RUNNING),
            )
        return len(rows)

    async def list_items(
        self, collection_id: int, *, page: int, size: int
    ) -> tuple[list[ItemReport], int]:
        """요청 하나의 항목을 페이지로 돌려준다. (이 페이지, 전체 개수)"""
        async with self._pool.acquire() as conn:
            # **total 과 행 목록이 같은 시점을 조회해야 한다.** ScanRepository.list_items
            # 와 같은 이유다. read_committed 는 문장마다 스냅샷을 새로 잡는다.
            async with conn.transaction(isolation="repeatable_read"):
                total = await conn.fetchval(_ITEMS_TOTAL, collection_id)
                rows = await conn.fetch(_ITEMS_PAGE, collection_id, (page - 1) * size, size)
        return [_report_of(row) for row in rows], int(total)

    async def unreported(self, collection_id: int, *, limit: int) -> list[ItemReport]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_UNREPORTED, collection_id, limit)
        return [_report_of(row) for row in rows]

    async def collections_pending_report(self) -> list[tuple[int, str | None]]:
        """미보고 종료 항목이 있는 컬렉션과 그 `callback_url`. 보고 루프가 이걸로 돕니다."""
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_COLLECTIONS_WITH_UNREPORTED)
        return [(row["collection_id"], row["callback_url"]) for row in rows]

    async def mark_reported(self, ticket_ids: list[int]) -> None:
        if not ticket_ids:
            return
        async with self._pool.acquire() as conn:
            await conn.execute(_MARK_REPORTED, ticket_ids)

    async def reports_by_file_ref(self, file_refs: list[str]) -> list[ItemReport]:
        if not file_refs:
            return []
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_REPORTS_BY_FILE_REF, file_refs)
        return [_report_of(row) for row in rows]

    async def reports_by_ticket_id(self, ticket_ids: list[int]) -> list[ItemReport]:
        if not ticket_ids:
            return []
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_REPORTS_BY_TICKET_ID, ticket_ids)
        return [_report_of(row) for row in rows]

    async def get(self, collection_id: int) -> Collection | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, collection_id)
        return _collection_of(row) if row else None

    async def fetch_connection(
        self, job_connection_ref: str
    ) -> tuple[str, dict[str, Any], str | None] | None:
        """`job_connection_ref` 를 `connection_id` 로 해석한다 (설계문서 0002 13장).

        문자열이 숫자가 아니면 그런 커넥션이 없다는 뜻과 같으므로 예외를
        던지지 않고 None 을 돌려준다.
        """
        try:
            connection_id = int(job_connection_ref)
        except ValueError:
            return None

        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_FETCH_CONNECTION, connection_id)
        if row is None:
            return None

        config = json.loads(row["config"]) if isinstance(row["config"], str) else row["config"]
        return row["connection_type"], config, row["secret"]
