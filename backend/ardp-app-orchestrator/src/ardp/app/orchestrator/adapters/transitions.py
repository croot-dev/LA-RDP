"""`pipeline_file` 의 상태 기계 — **선점과 전이가 실제로 일어나는 곳.**

오케스트레이터가 소유하는 테이블은 넷이다 (ADR 0012 §4).

    job · job_file                    지시서와 등록 대기열
    pipeline_file                     파일의 현재 상태  ← 이 파일이 다룬다
    pipeline_file_event               리니지의 «정본»   ← 이 파일이 다룬다

⚠️ 이 연결을 워커 스레드에 넘기지 않는다. 스레드는 I/O 만 하고 DB 쓰기는
메인 스레드에서 직렬로 한다 (`stages/runner.py` 참고).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from ardp.app.orchestrator.state import FileEvent, PipelineFile, Status, Step
from psycopg.rows import dict_row
from psycopg.types.json import Json
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConnectionSettings(BaseSettings):
    """진행 상태 보관소의 접속 정보. **소스는 루트 `.env` 하나다** (규칙 2).

    기본값을 두지 않는다 — 계정·호스트·DB 이름이 코드에 박히면 「교체 =
    `.env` 한 줄」이 거짓이 되고, 키를 빠뜨려도 조용히 뜬다.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    pg_dsn: str


#: 단계가 «읽는» 컬럼. DB 행 전부가 아니다.
FILE_FIELDS = (
    "file_id",
    "job_id",
    "connection_id",
    "source",
    "source_uri",
    "source_version",
    "size_bytes",
    "status",
    "raw_uri",
    "extract_uri",
    "analyze_uri",
    "bundle_uri",
    "delivered_uri",
    "extract_job_ref",
    "analyze_job_ref",
    "attempt_count",
    "error",
)

_COLUMNS = ", ".join(FILE_FIELDS)

#: `claim` 의 RETURNING 전용. CTE(`picked`)에도 `file_id` 가 있어서 한정하지 않으면
#: 「column reference "file_id" is ambiguous」로 죽는다 — 실제로 그랬다.
_COLUMNS_QUALIFIED = ", ".join(f"f.{name}" for name in FILE_FIELDS)

#: 단계가 채울 수 있는 컬럼. 여기 없는 이름은 오타이므로 터뜨린다.
WRITABLE = frozenset(
    {
        "size_bytes",
        "raw_uri",
        "extract_uri",
        "analyze_uri",
        "bundle_uri",
        "delivered_uri",
        "extract_job_ref",
        "analyze_job_ref",
        "extract_submitted_at",
        "analyze_submitted_at",
        "extract_polled_at",
        "analyze_polled_at",
    }
)


class SchemaMissing(RuntimeError):
    """`ardp` 스키마가 없다. 조용히 빈 결과를 돌려주지 않는다."""


@contextmanager
def connect(dsn: str) -> Iterator[psycopg.Connection]:
    """단계 런 하나가 쓰는 연결. 런이 끝나면 닫는다."""
    conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=False)
    try:
        yield conn
    finally:
        conn.close()


def to_file(row: dict[str, Any]) -> PipelineFile:
    #: 모르는 상태값은 그대로 두지 않고 «죽는다» — 여기는 우리 테이블이라
    #: 우리가 안 쓰는 값이 들어 있으면 그것은 마이그레이션 사고다.
    #: 컴포넌트 «응답»의 모르는 값을 관대하게 다루는 것(ADR 0011)과 다른 상황이다.
    return PipelineFile(
        file_id=row["file_id"],
        job_id=row["job_id"],
        connection_id=row["connection_id"],
        source=row["source"],
        source_uri=row["source_uri"],
        status=Status(row["status"]),
        source_version=row["source_version"],
        size_bytes=row["size_bytes"],
        raw_uri=row["raw_uri"],
        extract_uri=row["extract_uri"],
        analyze_uri=row["analyze_uri"],
        bundle_uri=row["bundle_uri"],
        delivered_uri=row["delivered_uri"],
        extract_job_ref=row["extract_job_ref"],
        analyze_job_ref=row["analyze_job_ref"],
        attempt_count=row["attempt_count"],
        error=row["error"],
    )


class Transitions:
    """`pipeline_file` 에 대한 유일한 통로. 연결을 «소유하지 않는다»."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    # ── ① 선점 ───────────────────────────────────────────────────────

    def claim(
        self,
        *,
        status: Status,
        limit: int,
        run_ref: str,
        stale_minutes: int,
        connection_id: int | None = None,
    ) -> list[PipelineFile]:
        """**여기서 커밋한다.** 그것이 이 프로토콜의 전부다.

        선점 표시를 찍고 «1초 안에» DB 잠금을 놓는다. 이후 처리 전체는
        `claimed_at` 이 지킨다. 잠금을 처리 내내 쥐고 있으면

          · 500행이 오래 잠겨 VACUUM 이 dead tuple 을 회수하지 못한다
          · 490번째에서 죽으면 앞의 489건이 «전부» 롤백된다

        **선점 가능 조건이 회수를 겸하므로 별도 청소 작업이 없다** —
        `claimed_at` 이 만료된 행은 그 자체로 다시 대기열이다. 컴포넌트나
        오케스트레이터를 갈아끼워도 물고 있던 작업이 사라지지 않는 이유가
        이것이다 (ADR 0011 §3).
        """
        where_connection = (
            "AND connection_id = %(connection_id)s" if connection_id is not None else ""
        )
        rows = self._conn.execute(
            f"""
            WITH picked AS (
                SELECT file_id FROM ardp.pipeline_file
                 WHERE status = %(status)s
                   {where_connection}
                   AND (claimed_at IS NULL
                        OR claimed_at < now() - make_interval(mins => %(stale)s))
                 ORDER BY created_at
                 LIMIT %(limit)s
                   FOR UPDATE SKIP LOCKED
            )
            UPDATE ardp.pipeline_file f
               SET claimed_at = now(), claimed_by = %(run_ref)s
              FROM picked p
             WHERE f.file_id = p.file_id
         RETURNING {_COLUMNS_QUALIFIED}
            """,
            {
                "status": status.value,
                "connection_id": connection_id,
                "stale": stale_minutes,
                "limit": limit,
                "run_ref": run_ref,
            },
        ).fetchall()
        self._conn.commit()
        return [to_file(r) for r in rows]

    def select(
        self,
        *,
        status: Status,
        limit: int,
        connection_id: int | None = None,
    ) -> list[PipelineFile]:
        """선점 «없이» 집어온다. 벌크 조회처럼 수 초에 끝나는 단계용."""
        where_connection = (
            "AND connection_id = %(connection_id)s" if connection_id is not None else ""
        )
        rows = self._conn.execute(
            f"""
            SELECT {_COLUMNS} FROM ardp.pipeline_file
             WHERE status = %(status)s
               {where_connection}
             ORDER BY created_at
             LIMIT %(limit)s
            """,
            {"status": status.value, "connection_id": connection_id, "limit": limit},
        ).fetchall()
        return [to_file(r) for r in rows]

    # ── ② 전진 ───────────────────────────────────────────────────────

    def complete(self, file_id: int, *, status: Status, **fields: Any) -> None:
        """상태를 전진시키고 선점을 놓는다. **커밋하지 않는다** — 호출자가 한다.

        이벤트 기록과 «같은 트랜잭션»이어야 하기 때문이다. 나뉘면 상태는
        넘어갔는데 리니지에 그 단계가 없는 행이 생긴다.

        ── `attempt_count = 0` 이 여기 있는 이유 (ADR 0011 §3) ─────────
        **`attempt_count` 는 「이 단계에서 연속으로 몇 번 실패했나」다.**
        「이 파일이 태어나서 겪은 모든 실패의 총합」이 아니다.

        전진할 때 되돌리지 않으면 이렇게 된다 — 파일 하나가 여섯 단계를 지나는
        동안 서로 다른 시점의 일시적 장애가 3번 누적되면, 마지막 단계의
        평범한 순단 «한 번»에 파일이 죽는다. 3월과 5월의 빚 때문에 7월에 죽는 셈이다.

        그러면 재시도 한계가 아니라 **수명 제한**으로 작동한다 —
        오래 살아남은 파일일수록 죽기 쉬워지는데, 아무도 그것을 의도하지 않았다.
        """
        unknown = set(fields) - WRITABLE
        if unknown:
            raise ValueError(f"쓸 수 없는 컬럼: {sorted(unknown)}")

        assignments = ", ".join(f"{name} = %({name})s" for name in fields)
        self._conn.execute(
            f"""
            UPDATE ardp.pipeline_file
               SET status = %(status)s,
                   attempt_count = 0,
                   claimed_at = NULL, claimed_by = NULL,
                   status_changed_at = now()
                   {"," + assignments if assignments else ""}
             WHERE file_id = %(file_id)s
            """,
            {"status": status.value, "file_id": file_id, **fields},
        )

    def touch(self, file_id: int, **fields: Any) -> None:
        """전이하지 «않고» 컬럼만 갱신한다.

        폴링에서 아직 `running` 인 건이 이것이다. **전진이 아니므로
        `attempt_count` 를 되돌리지 않는다** — 아직 같은 단계에 있다.
        """
        unknown = set(fields) - WRITABLE
        if unknown:
            raise ValueError(f"쓸 수 없는 컬럼: {sorted(unknown)}")
        if not fields:
            return
        assignments = ", ".join(f"{name} = %({name})s" for name in fields)
        self._conn.execute(
            f"UPDATE ardp.pipeline_file SET {assignments} WHERE file_id = %(file_id)s",
            {"file_id": file_id, **fields},
        )

    def release(self, file_id: int) -> None:
        """선점만 놓는다. **상태도 `attempt_count` 도 건드리지 않는다.**

        일시적 신호(`Transient`)가 여기로 온다 — 올리지도 않았으니 되돌릴 것도 없다.
        """
        self._conn.execute(
            "UPDATE ardp.pipeline_file SET claimed_at = NULL, claimed_by = NULL WHERE file_id = %s",
            (file_id,),
        )

    def fail(self, file_id: int, *, error: str, max_attempt_count: int) -> bool:
        """재시도 한계를 넘으면 `FAILED` 로 격리한다. 넘지 않았으면 선점만 놓는다.

        돌려주는 값은 「격리됐는가」다. 호출자가 이벤트를 FAILED 로 남길지 정한다.

        **여기 오는 것은 «진짜 고장»뿐이다** — 4xx·5xx. 연결 거부와 429 는
        `Transient` 라 `release()` 로 간다 (ADR 0011).
        """
        row = self._conn.execute(
            """
            UPDATE ardp.pipeline_file
               SET attempt_count = attempt_count + 1,
                   error = %(error)s,
                   claimed_at = NULL, claimed_by = NULL,
                   status = CASE WHEN attempt_count + 1 >= %(limit)s
                                 THEN %(failed)s ELSE status END,
                   status_changed_at = CASE WHEN attempt_count + 1 >= %(limit)s
                                            THEN now() ELSE status_changed_at END
             WHERE file_id = %(file_id)s
         RETURNING status
            """,
            {
                "error": error[:4000],
                "limit": max_attempt_count,
                "failed": Status.FAILED.value,
                "file_id": file_id,
            },
        ).fetchone()
        return bool(row and row["status"] == Status.FAILED.value)

    # ── ③ 리니지 ─────────────────────────────────────────────────────

    def record(self, event: FileEvent) -> None:
        """**커밋하지 않는다.** `complete()` 와 한 트랜잭션이어야 한다.

        이 테이블이 계보의 **정본**이다 (ADR 0012 §6). Dagster 의 asset 그래프는
        컴포넌트 단위의 «창»이지 정본이 아니다 — 엔진을 지워도 계보는 남아야 한다.
        """
        self._conn.execute(
            """
            INSERT INTO ardp.pipeline_file_event
                   (file_id, step, status, input_uri, output_uri,
                    external_job_ref, component_version, policy_version,
                    dagster_run_ref, error, extra)
                 VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event.file_id,
                event.step.value,
                event.status.value,
                Json(event.input_uri),
                Json(event.output_uri),
                event.external_job_ref,
                event.component_version,
                event.policy_version,
                event.dagster_run_ref,
                event.error,
                Json(event.extra),
            ),
        )

    def events(self, file_id: int) -> list[FileEvent]:
        """번들에 담을 리니지 조회."""
        rows = self._conn.execute(
            """
            SELECT file_id, step, status, input_uri, output_uri,
                   external_job_ref, component_version, policy_version,
                   dagster_run_ref, error, extra, occurred_at
              FROM ardp.pipeline_file_event
             WHERE file_id = %s
             ORDER BY occurred_at, event_id
            """,
            (file_id,),
        ).fetchall()
        return [
            FileEvent(
                file_id=r["file_id"],
                step=Step(r["step"]),
                status=r["status"],
                input_uri=r["input_uri"] or [],
                output_uri=r["output_uri"] or [],
                external_job_ref=r["external_job_ref"],
                component_version=r["component_version"],
                policy_version=r["policy_version"],
                dagster_run_ref=r["dagster_run_ref"],
                error=r["error"],
                extra=r["extra"] or {},
                occurred_at=r["occurred_at"],
            )
            for r in rows
        ]

    def file(self, file_id: int) -> PipelineFile | None:
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM ardp.pipeline_file WHERE file_id = %s",
            (file_id,),
        ).fetchone()
        return to_file(row) if row else None

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()


__all__ = [
    "FILE_FIELDS",
    "ConnectionSettings",
    "WRITABLE",
    "SchemaMissing",
    "Transitions",
    "connect",
    "to_file",
]
