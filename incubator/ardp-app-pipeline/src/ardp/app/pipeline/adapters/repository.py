"""DB 접근 — 주요 쿼리 여덟 개와 선점 프로토콜.

**SQL 이 이 파일 밖으로 나가지 않는다.** 단계 코드가 쿼리를 직접 쓰기 시작하면
「어느 단계가 어떤 잠금을 거는지」를 8군데에서 확인해야 하고, 선점 프로토콜처럼
«정확히 이 순서여야 하는» 것은 그렇게 흩어진 순간 어긋난다.

트랜잭션 경계도 여기서 정한다. 커밋 시점이 곧 선점 프로토콜의 그림이다.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Json

from ..state import (
    Connection,
    EventStatus,
    FileEvent,
    Job,
    JobFile,
    JobStatus,
    PipelineFile,
    Status,
    Step,
)

#: `pipeline_file` 에서 단계가 실제로 읽는 컬럼. `SELECT *` 를 쓰지 않는 이유는
#: 컬럼이 늘 때마다 전송량이 조용히 늘기 때문이다 — 100만 행에서는 그게 보인다.
_FILE_FIELDS = (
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

_FILE_COLUMNS = ", ".join(_FILE_FIELDS)

#: `claim` 의 RETURNING 전용. CTE(`picked`)에도 `file_id` 가 있어서 한정하지 않으면
#: 「column reference "file_id" is ambiguous」로 죽는다 — 실제로 그랬다.
_FILE_COLUMNS_QUALIFIED = ", ".join(f"f.{name}" for name in _FILE_FIELDS)


class SchemaMissing(RuntimeError):
    """`ardp` 스키마가 없다. 조용히 빈 결과를 돌려주지 않는다."""


@contextmanager
def connect(dsn: str) -> Iterator[psycopg.Connection]:
    """단계 런 하나가 쓰는 연결. 런이 끝나면 닫는다.

    ⚠️ 이 연결을 워커 스레드에 넘기지 않는다. 스레드는 I/O 만 하고
    DB 쓰기는 메인 스레드에서 직렬로 한다.
    """
    conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=False)
    try:
        yield conn
    finally:
        conn.close()


def _file(row: dict[str, Any]) -> PipelineFile:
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


@dataclass(slots=True)
class Progress:
    status: Status
    file_count: int
    in_progress_count: int


class Repository:
    """`ardp` 스키마에 대한 유일한 통로. 연결을 «소유하지 않는다»."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    # ── 스키마 ───────────────────────────────────────────────────────

    def create_schema(self) -> None:
        """DDL 을 적용한다. 전부 IF NOT EXISTS 라 몇 번 돌려도 안전하다.

        패키지 리소스는 `importlib.resources` 로 읽는다 — 경로로 읽으면
        네이티브 아티팩트에서 사라진다 (test_08).
        """
        ddl = resources.files(__package__).joinpath("schema.sql").read_text(encoding="utf-8")
        self._conn.execute(ddl)
        self._conn.commit()

    def schema_exists(self) -> bool:
        row = self._conn.execute("SELECT to_regclass('ardp.pipeline_file') AS t").fetchone()
        return bool(row and row["t"])

    def require_schema(self) -> None:
        if not self.schema_exists():
            raise SchemaMissing(
                "ardp.pipeline_file 이 없다 — `python -m ardp.app.pipeline doctor --create-schema`"
            )

    # ── Job ──────────────────────────────────────────────────────────

    def create_job(
        self,
        *,
        title: str,
        dest_type: str,
        dest_config: dict,
        files: Sequence[JobFile],
        created_by: str | None = None,
    ) -> int:
        """`POST /jobs` 의 전부. **pipeline_file 을 만들지 않는다.**

        무거운 등록은 discover 가 한다. 파일 10만 건을 골라도 여기는 INSERT 뿐이라
        API 가 가볍다.

        Job 은 `DRAFT` 로 생성된다 — «등록(apply)»과 «실행(start)»을 UI 에서
        나누기 위해서다. `start_job()` 이 호출되기 전까지 discover 의 대기열
        쿼리가 이 Job 의 파일을 집어가지 않는다.
        """
        row = self._conn.execute(
            """
            INSERT INTO ardp.job (title, status, dest_type, dest_config, file_count, created_by)
                 VALUES (%s, %s, %s, %s, %s, %s)
              RETURNING job_id
            """,
            (title, JobStatus.DRAFT.value, dest_type, Json(dest_config), len(files), created_by),
        ).fetchone()
        assert row is not None
        job_id = row["job_id"]

        with self._conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO ardp.job_file
                       (job_id, connection_id, source, source_uri,
                        size_bytes, modified_at, source_version, scan_file_id)
                     VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                [
                    (
                        job_id,
                        f.connection_id,
                        f.source,
                        f.source_uri,
                        f.size_bytes,
                        f.modified_at,
                        f.source_version,
                        f.scan_file_id,
                    )
                    for f in files
                ],
            )
        self._conn.commit()
        return job_id

    def job(self, job_id: int) -> Job | None:
        row = self._conn.execute(
            """
            SELECT job_id, title, status, dest_type, dest_config, file_count, delivered_uri
              FROM ardp.job WHERE job_id = %s
            """,
            (job_id,),
        ).fetchone()
        if row is None:
            return None
        return Job(
            job_id=row["job_id"],
            title=row["title"],
            status=JobStatus(row["status"]),
            dest_type=row["dest_type"],
            dest_config=row["dest_config"],
            file_count=row["file_count"],
            delivered_uri=row["delivered_uri"],
        )

    def start_job(self, job_id: int) -> bool:
        """`DRAFT` → `RUNNING`. UI 의 "start" 버튼이 부르는 전부다.

        `DRAFT` 가 아닌 Job(이미 시작됐거나 끝난 Job)에 부르면 조용히 `False` —
        중복 클릭이 두 번째 실행을 만들지 않는다.
        """
        row = self._conn.execute(
            """
            UPDATE ardp.job SET status = %s, updated_at = now()
             WHERE job_id = %s AND status = %s
         RETURNING job_id
            """,
            (JobStatus.RUNNING.value, job_id, JobStatus.DRAFT.value),
        ).fetchone()
        self._conn.commit()
        return row is not None

    # ── ⑧ 등록 대기열 선점 (discover) ────────────────────────────────

    def claim_job_files(self, *, limit: int, job_id: int | None = None) -> list[JobFile]:
        """`job_file` 에는 `claimed_at` 이 없다 — 트랜잭션 잠금만으로 충분하다.

        discover 는 DB 안에서만 움직여 chunk 하나가 초 단위로 끝난다.
        **커밋하지 않는다.** 호출자가 등록까지 마치고 한 번에 커밋한다.

        `job.status = 'RUNNING'` 인 Job 의 파일만 집는다 — `DRAFT`(등록만 되고
        아직 시작 안 함)는 여기서 걸러진다. `start_job()` 이 불려야 보인다.
        """
        rows = self._conn.execute(
            f"""
            SELECT f.job_file_id, f.job_id, f.connection_id, f.source, f.source_uri,
                   f.size_bytes, f.modified_at, f.source_version, f.scan_file_id
              FROM ardp.job_file f
              JOIN ardp.job j ON j.job_id = f.job_id
             WHERE f.registered_at IS NULL
               AND j.status = 'RUNNING'
               {"AND f.job_id = %(job_id)s" if job_id is not None else ""}
             ORDER BY f.job_file_id
             LIMIT %(limit)s
               FOR UPDATE OF f SKIP LOCKED
            """,
            {"job_id": job_id, "limit": limit},
        ).fetchall()
        return [
            JobFile(
                job_file_id=r["job_file_id"],
                job_id=r["job_id"],
                connection_id=r["connection_id"],
                source=r["source"],
                source_uri=r["source_uri"],
                source_version=r["source_version"],
                size_bytes=r["size_bytes"],
                modified_at=r["modified_at"],
                scan_file_id=r["scan_file_id"],
            )
            for r in rows
        ]

    def register(self, entry: JobFile) -> int | None:
        """`job_file` 한 줄 → `pipeline_file` 한 행.

        `uq_pipeline_file_identity` 에 걸리면 **이미 처리된 파일**이다.
        예외로 터뜨리지 않고 `None` 을 돌려 호출자가 「건너뜀」으로 세게 한다 —
        같은 파일을 두 Job 에 담는 것을 아직 지원하지 않는 동안은 이것이 정상 경로다.

        **커밋하지 않는다.** `claim_job_files()` 가 걸어 둔 행 잠금이 chunk 를
        마칠 때까지 살아 있어야 하므로, 커밋은 호출자가 한 번만 한다.
        INSERT 실패가 그 트랜잭션 전체를 무너뜨리지 않도록 세이브포인트를 쓴다.
        """
        try:
            with self._conn.transaction():  # 이미 트랜잭션 안이므로 세이브포인트가 된다
                row = self._conn.execute(
                    """
                    INSERT INTO ardp.pipeline_file
                           (job_id, connection_id, scan_file_id, source,
                            source_uri, source_version, size_bytes, status)
                         VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                      RETURNING file_id
                    """,
                    (
                        entry.job_id,
                        entry.connection_id,
                        entry.scan_file_id,
                        entry.source,
                        entry.source_uri,
                        entry.source_version,
                        entry.size_bytes,
                        Status.DISCOVERED.value,
                    ),
                ).fetchone()
                assert row is not None
                file_id: int | None = row["file_id"]
        except psycopg.errors.UniqueViolation:
            file_id = None
            self._conn.execute(
                "UPDATE ardp.job_file SET registered_at = now(), error = %s WHERE job_file_id = %s",
                ("이미 처리된 파일 (uq_pipeline_file_identity)", entry.job_file_id),
            )
        else:
            self._conn.execute(
                "UPDATE ardp.job_file SET registered_at = now(), file_id = %s"
                " WHERE job_file_id = %s",
                (file_id, entry.job_file_id),
            )
        return file_id

    # ── 커넥션 (Data Connector 소유 — 읽기만 한다) ───────────────────

    def connection(self, connection_id: int) -> Connection | None:
        """ingest 가 드라이버를 만들려면 `source_type` 과 `config` 가 필요하다.

        discover 는 이 테이블을 «보지 않는다» — `job_file` 이 스냅샷을 들고 있다.
        읽는 곳을 ingest 하나로 좁혀 두면 계약면이 어디인지가 분명해진다.
        """
        row = self._conn.execute(
            """
            SELECT connection_id, name, source_type, config, is_enabled
              FROM ardp.source_connection WHERE connection_id = %s
            """,
            (connection_id,),
        ).fetchone()
        if row is None:
            return None
        return Connection(
            connection_id=row["connection_id"],
            name=row["name"],
            source_type=row["source_type"],
            config=row["config"],
            is_enabled=row["is_enabled"],
        )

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

          · 500행이 25분간 잠겨 VACUUM 이 dead tuple 을 회수하지 못한다
          · 490번째에서 죽으면 앞의 489건이 «전부» 롤백된다

        선점 가능 조건이 회수를 겸하므로 별도 청소 작업이 없다 —
        `claimed_at` 이 만료된 행은 그 자체로 다시 대기열이다.
        """
        rows = self._conn.execute(
            f"""
            WITH picked AS (
                SELECT file_id FROM ardp.pipeline_file
                 WHERE status = %(status)s
                   {"AND connection_id = %(connection_id)s" if connection_id is not None else ""}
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
         RETURNING {_FILE_COLUMNS_QUALIFIED}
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
        return [_file(r) for r in rows]

    def select(
        self,
        *,
        status: Status,
        limit: int,
        connection_id: int | None = None,
    ) -> list[PipelineFile]:
        """선점 없이 집어온다. 벌크 조회처럼 «수 초에 끝나는» 단계용."""
        rows = self._conn.execute(
            f"""
            SELECT {_FILE_COLUMNS} FROM ardp.pipeline_file
             WHERE status = %(status)s
               {"AND connection_id = %(connection_id)s" if connection_id is not None else ""}
             ORDER BY created_at
             LIMIT %(limit)s
            """,
            {"status": status.value, "connection_id": connection_id, "limit": limit},
        ).fetchall()
        return [_file(r) for r in rows]

    # ── ② 단계 완료 (파일마다 개별 커밋) ─────────────────────────────

    #: 단계가 채울 수 있는 컬럼. 여기 없는 이름은 오타이므로 터뜨린다.
    _WRITABLE = frozenset(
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

    def complete(self, file_id: int, *, status: Status, **fields: Any) -> None:
        """상태를 전진시키고 선점을 놓는다. **커밋하지 않는다** — 호출자가 한다.

        이벤트 기록과 «같은 트랜잭션»이어야 하기 때문이다. 나뉘면
        상태는 넘어갔는데 리니지에 그 단계가 없는 행이 생긴다.
        """
        unknown = set(fields) - self._WRITABLE
        if unknown:
            raise ValueError(f"쓸 수 없는 컬럼: {sorted(unknown)}")

        assignments = ", ".join(f"{name} = %({name})s" for name in fields)
        self._conn.execute(
            f"""
            UPDATE ardp.pipeline_file
               SET status = %(status)s,
                   claimed_at = NULL, claimed_by = NULL,
                   status_changed_at = now()
                   {"," + assignments if assignments else ""}
             WHERE file_id = %(file_id)s
            """,
            {"status": status.value, "file_id": file_id, **fields},
        )

    def touch(self, file_id: int, **fields: Any) -> None:
        """전이하지 «않고» 컬럼만 갱신한다. 폴링에서 아직 `running` 인 건이 이것이다.

        `*_polled_at` 을 찍어 두지 않으면 다음 주기가 백오프 없이 같은 건을 또 묻는다.
        **커밋하지 않는다.**
        """
        unknown = set(fields) - self._WRITABLE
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
        """선점만 놓는다. 상태도 `attempt_count` 도 건드리지 않는다.

        외주 429 가 이 경로다 — 정상적인 백프레셔이므로 재시도 횟수를 올리면
        안 되고, 그렇다고 선점을 쥐고 있으면 다음 런이 못 집어간다.
        **커밋하지 않는다.**
        """
        self._conn.execute(
            "UPDATE ardp.pipeline_file SET claimed_at = NULL, claimed_by = NULL WHERE file_id = %s",
            (file_id,),
        )

    def fail(self, file_id: int, *, error: str, max_attempt_count: int) -> bool:
        """재시도 한계를 넘으면 `FAILED` 로 격리한다. 넘지 않았으면 선점만 놓는다.

        돌려주는 값은 「격리됐는가」다. 호출자가 이벤트를 FAILED 로 남길지 정한다.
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

    # ── 리니지 ───────────────────────────────────────────────────────

    def record(self, event: FileEvent) -> None:
        """**커밋하지 않는다.** `complete()` 와 한 트랜잭션이어야 한다."""
        self._conn.execute(
            """
            INSERT INTO ardp.pipeline_file_event
                   (file_id, step, status, input_uri, output_uri,
                    external_job_ref, component_version, dagster_run_ref, error, extra)
                 VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event.file_id,
                event.step.value,
                event.status.value,
                Json(event.input_uri),
                Json(event.output_uri),
                event.external_job_ref,
                event.component_version,
                event.dagster_run_ref,
                event.error,
                Json(event.extra),
            ),
        )

    def events(self, file_id: int) -> list[FileEvent]:
        """⑦ 번들에 담을 리니지 조회."""
        rows = self._conn.execute(
            """
            SELECT file_id, step, status, input_uri, output_uri,
                   external_job_ref, component_version, dagster_run_ref, error,
                   extra, occurred_at
              FROM ardp.pipeline_file_event
             WHERE file_id = %s ORDER BY occurred_at, event_id
            """,
            (file_id,),
        ).fetchall()
        return [
            FileEvent(
                file_id=r["file_id"],
                step=Step(r["step"]),
                status=EventStatus(r["status"]),
                input_uri=r["input_uri"],
                output_uri=r["output_uri"],
                external_job_ref=r["external_job_ref"],
                component_version=r["component_version"],
                dagster_run_ref=r["dagster_run_ref"],
                error=r["error"],
                extra=r["extra"],
                occurred_at=r["occurred_at"],
            )
            for r in rows
        ]

    def file(self, file_id: int) -> PipelineFile | None:
        row = self._conn.execute(
            f"SELECT {_FILE_COLUMNS} FROM ardp.pipeline_file WHERE file_id = %s",
            (file_id,),
        ).fetchone()
        return _file(row) if row else None

    # ── ③ 진행률 ─────────────────────────────────────────────────────

    def progress(self, job_id: int) -> list[Progress]:
        """화면이 가장 자주 부르는 쿼리. Dagster UI 가 못 보여주는 것이 이것이다."""
        rows = self._conn.execute(
            """
            SELECT status,
                   count(*)                                       AS file_count,
                   count(*) FILTER (WHERE claimed_at IS NOT NULL) AS in_progress_count
              FROM ardp.pipeline_file
             WHERE job_id = %s
             GROUP BY status
            """,
            (job_id,),
        ).fetchall()
        return [
            Progress(
                status=Status(r["status"]),
                file_count=r["file_count"],
                in_progress_count=r["in_progress_count"],
            )
            for r in rows
        ]

    def pending_job_files(self, job_id: int | None = None) -> int:
        """등록 대기 — `discover_sensor` 가 「일감이 있나」를 묻는 값.

        `claim_job_files()` 와 같은 필터(`job.status = 'RUNNING'`)를 써야 한다 —
        안 그러면 센서가 `DRAFT` Job 을 보고 런을 띄웠다가 빈손으로 끝난다.
        """
        row = self._conn.execute(
            f"""
            SELECT count(*) AS n
              FROM ardp.job_file f
              JOIN ardp.job j ON j.job_id = f.job_id
             WHERE f.registered_at IS NULL
               AND j.status = 'RUNNING'
               {"AND f.job_id = %(job_id)s" if job_id is not None else ""}
            """,
            {"job_id": job_id},
        ).fetchone()
        return int(row["n"]) if row else 0

    def pending(self, status: Status) -> int:
        """센서가 「일감이 있나」를 묻는 값."""
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.pipeline_file WHERE status = %s",
            (status.value,),
        ).fetchone()
        return int(row["n"]) if row else 0

    def connections_pending(self, status: Status) -> list[int]:
        """커넥션마다 런을 하나씩 띄우기 위한 목록."""
        rows = self._conn.execute(
            """
            SELECT DISTINCT connection_id FROM ardp.pipeline_file
             WHERE status = %s AND connection_id IS NOT NULL
             ORDER BY connection_id
            """,
            (status.value,),
        ).fetchall()
        return [r["connection_id"] for r in rows]

    # ── ④ 외주 in-flight 예산 ────────────────────────────────────────

    def in_flight(self, *, component: str, timeout_minutes: int) -> int:
        """`EXTRACT_SUBMITTED` 개수가 곧 「외주가 물고 있는 작업 수」다.

        외주에 물어볼 필요가 없다. 타임아웃 지난 건은 곧 FAILED 가 되므로
        예산에서 미리 뺀다 — 아니면 죽은 건이 예산을 영원히 잡는다.
        """
        status, column = _SUBMISSION[component]
        row = self._conn.execute(
            f"""
            SELECT count(*) AS n FROM ardp.pipeline_file
             WHERE status = %(status)s
               AND {column} > now() - make_interval(mins => %(timeout)s)
            """,
            {"status": status.value, "timeout": timeout_minutes},
        ).fetchone()
        return int(row["n"]) if row else 0

    # ── ⑥ 폴링 대상 선정 ─────────────────────────────────────────────

    def poll_candidates(
        self, *, component: str, limit: int, backoff_minutes: int
    ) -> list[PipelineFile]:
        """콜백 온 것 먼저, 안 온 것은 백오프 지난 것만.

        콜백이 안 온 건도 집어오므로 **콜백이 유실돼도 영구 정지는 없다** —
        타임아웃 판정을 받고 정리된다.
        """
        status, _ = _SUBMISSION[component]
        callback = f"{component}_callback_at"
        polled = f"{component}_polled_at"
        rows = self._conn.execute(
            f"""
            SELECT {_FILE_COLUMNS} FROM ardp.pipeline_file
             WHERE status = %(status)s
               AND ( ({callback} IS NOT NULL
                      AND ({polled} IS NULL OR {polled} < {callback}))
                  OR {polled} IS NULL
                  OR {polled} < now() - make_interval(mins => %(backoff)s) )
             ORDER BY ({callback} IS NULL), created_at
             LIMIT %(limit)s
               FOR UPDATE SKIP LOCKED
            """,
            {"status": status.value, "backoff": backoff_minutes, "limit": limit},
        ).fetchall()
        return [_file(r) for r in rows]

    def note_callback(self, *, component: str, job_ref: str) -> bool:
        """콜백 수신인데 결과(산출물 위치)가 같이 안 왔을 때 — 신호만 남긴다.

        **상태를 바꾸지 않는다.** 결과가 없으니 바꿀 게 없다 — 대신 다음
        폴링이 이 파일을 백오프 없이 우선순위 맨 앞에서 집어가게 만든다.
        결과가 같이 왔다면 이걸 부르지 말고 `resolve_callback()` 을 쓴다.
        """
        column = f"{component}_callback_at"
        ref_column = f"{component}_job_ref"
        row = self._conn.execute(
            f"""
            UPDATE ardp.pipeline_file SET {column} = now()
             WHERE {ref_column} = %s
         RETURNING file_id
            """,
            (job_ref,),
        ).fetchone()
        self._conn.commit()
        return row is not None

    def resolve_callback(
        self, *, component: str, job_ref: str, output_uri: str
    ) -> PipelineFile | None:
        """콜백이 결과(산출물 위치)를 싣고 왔을 때 — **그 자리에서 바로 전이한다.**

        폴링을 기다리지 않는다. `WHERE status = 제출 상태` 로 막아서 멱등하다 —
        중복 콜백이 오거나 마침 폴링이 같은 파일을 먼저 처리했으면, 이 조건에
        안 걸려 조용히 `None` 을 돌려준다. 둘 중 **먼저 반영되는 쪽만** 실제로
        전이시키므로, 전이의 권한이 폴링 하나가 아니게 된 지금도 레이스로
        갈라지지 않는다.

        **커밋하지 않는다** — 리니지 기록(`record()`)과 같은 트랜잭션이어야
        한다. 호출자가 한 번에 커밋한다.
        """
        submitted, produced, uri_column = _RESOLUTION[component]
        callback_column = f"{component}_callback_at"
        row = self._conn.execute(
            f"""
            UPDATE ardp.pipeline_file
               SET status = %(produced)s,
                   {uri_column} = %(output_uri)s,
                   {callback_column} = now(),
                   claimed_at = NULL, claimed_by = NULL,
                   status_changed_at = now()
             WHERE {component}_job_ref = %(job_ref)s
               AND status = %(submitted)s
         RETURNING {_FILE_COLUMNS}
            """,
            {
                "produced": produced.value,
                "output_uri": output_uri,
                "job_ref": job_ref,
                "submitted": submitted.value,
            },
        ).fetchone()
        return _file(row) if row else None

    def expired_submissions(
        self, *, component: str, timeout_minutes: int, limit: int
    ) -> list[PipelineFile]:
        """타임아웃을 넘긴 제출. 폴링이 이것을 실패로 정리한다."""
        status, column = _SUBMISSION[component]
        rows = self._conn.execute(
            f"""
            SELECT {_FILE_COLUMNS} FROM ardp.pipeline_file
             WHERE status = %(status)s
               AND {column} < now() - make_interval(mins => %(timeout)s)
             ORDER BY created_at LIMIT %(limit)s
            """,
            {"status": status.value, "timeout": timeout_minutes, "limit": limit},
        ).fetchall()
        return [_file(r) for r in rows]

    # ── ⑤ 정체 감지 ──────────────────────────────────────────────────

    def recent_event_count(self, *, minutes: int) -> int:
        """**가장 넓게 막는 장치.** 개별 방어선은 «예상한» 실패만 막는다.

        처리할 파일이 남아 있는데 이 값이 0이면 원인이 무엇이든 멈춘 것이다 —
        예산 고갈 · 전이 버그 · 센서 미기동 · DB 커넥션 고갈이 전부 여기 걸린다.
        """
        row = self._conn.execute(
            """
            SELECT count(*) AS n FROM ardp.pipeline_file_event
             WHERE occurred_at > now() - make_interval(mins => %s)
            """,
            (minutes,),
        ).fetchone()
        return int(row["n"]) if row else 0

    # ── Job 단위 마무리 (job_finalize) ────────────────────────────────
    # 설계의 「배리어 없음」을 이 지점에서만 되짚는다 — state.py 모듈 docstring
    # 참고. 파일 단위 컨베이어는 ANALYZED/FAILED 에서 멈추고, 여기서부터는
    # 파일이 아니라 «Job」이 선점·완료의 단위다.

    def claim_jobs_ready_to_finalize(
        self, *, limit: int, run_ref: str, stale_minutes: int
    ) -> list[int]:
        """Job 의 모든 파일이 ANALYZED 또는 FAILED 에 도달하면 그 Job 을 선점한다.

        `total = file_count` 를 같이 보는 이유 — discover 가 아직 다 등록하지
        않은 Job(예: 1000건 중 500건만 pipeline_file 로 넘어온 상태)에서
        `pipeline_file` 이 0건이면 「대기 없음」이 참이 되어 준비된 것처럼
        보인다. 등록이 «전부» 끝났다는 것까지 같이 확인해야 한다.

        `FINALIZING` 으로 표시하고 **즉시 커밋한다** — pipeline_file 의
        `claim()` 과 같은 프로토콜이다. 크래시로 여기 갇힌 Job 은
        `stale_minutes` 뒤 다시 후보가 된다(아래 WHERE 의 두 번째 조건).
        """
        rows = self._conn.execute(
            """
            WITH counted AS (
                SELECT job_id,
                       count(*) AS total,
                       count(*) FILTER (WHERE status IN ('ANALYZED', 'FAILED')) AS terminal
                  FROM ardp.pipeline_file
                 GROUP BY job_id
            ),
            ready AS (
                SELECT j.job_id
                  FROM ardp.job j
                  JOIN counted c ON c.job_id = j.job_id
                 WHERE c.total = j.file_count
                   AND c.terminal = c.total
                   AND ( j.status = 'RUNNING'
                      OR (j.status = 'FINALIZING'
                          AND j.updated_at < now() - make_interval(mins => %(stale)s)) )
                 ORDER BY j.job_id
                 LIMIT %(limit)s
                   FOR UPDATE SKIP LOCKED
            )
            UPDATE ardp.job j
               SET status = 'FINALIZING', updated_at = now()
              FROM ready r
             WHERE j.job_id = r.job_id
         RETURNING j.job_id
            """,
            {"limit": limit, "stale": stale_minutes},
        ).fetchall()
        self._conn.commit()
        return [r["job_id"] for r in rows]

    def finalize_candidates(self, job_id: int) -> tuple[list[PipelineFile], list[PipelineFile]]:
        """이 Job 을 이룰 (성공한 파일들, 실패한 파일들)."""
        rows = self._conn.execute(
            f"SELECT {_FILE_COLUMNS} FROM ardp.pipeline_file WHERE job_id = %s ORDER BY file_id",
            (job_id,),
        ).fetchall()
        files = [_file(r) for r in rows]
        succeeded = [f for f in files if f.status is Status.ANALYZED]
        failed = [f for f in files if f.status is Status.FAILED]
        return succeeded, failed

    def record_job_finalize(
        self,
        *,
        job_id: int,
        run_ref: str,
        bundle_uri: str,
        delivered_uri: str,
        delivered_file_ids: list[int],
    ) -> None:
        """번들 업로드·배포가 **끝난 뒤** 부른다. 한 트랜잭션으로 커밋한다.

        성공한 파일은 DELIVERED 로 전진하고, 「이 파일이 Job 번들 X 에
        실렸다」는 이벤트가 남는다(리니지에 package·deliver 두 단계로).
        실패한 파일은 건드리지 않는다 — 이미 FAILED 이고 그 사유는
        실패한 단계의 이벤트에 남아 있다.
        """
        with self._conn.cursor() as cur:
            if delivered_file_ids:
                cur.execute(
                    "UPDATE ardp.pipeline_file SET status = %s, status_changed_at = now()"
                    " WHERE file_id = ANY(%s)",
                    (Status.DELIVERED.value, delivered_file_ids),
                )
                cur.executemany(
                    """
                    INSERT INTO ardp.pipeline_file_event
                           (file_id, step, status, output_uri, dagster_run_ref)
                         VALUES (%s, %s, %s, %s, %s)
                    """,
                    [
                        (file_id, step.value, EventStatus.SUCCEEDED.value, Json([uri]), run_ref)
                        for file_id in delivered_file_ids
                        for step, uri in ((Step.PACKAGE, bundle_uri), (Step.DELIVER, delivered_uri))
                    ],
                )
            cur.execute(
                "UPDATE ardp.job SET status = %s, delivered_uri = %s, updated_at = now()"
                " WHERE job_id = %s",
                (JobStatus.DONE.value, delivered_uri, job_id),
            )
        self._conn.commit()

    def pending_finalize_count(self) -> int:
        """센서가 「finalize 할 Job 이 있나」를 묻는 값. 커밋된 상태만 본다."""
        row = self._conn.execute(
            """
            SELECT count(*) AS n FROM (
                SELECT j.job_id
                  FROM ardp.job j
                  JOIN (
                        SELECT job_id, count(*) AS total,
                               count(*) FILTER (WHERE status IN ('ANALYZED', 'FAILED')) AS terminal
                          FROM ardp.pipeline_file GROUP BY job_id
                       ) c ON c.job_id = j.job_id
                 WHERE j.status = 'RUNNING' AND c.total = j.file_count AND c.terminal = c.total
            ) ready
            """
        ).fetchone()
        return int(row["n"]) if row else 0

    # ── 트랜잭션 ─────────────────────────────────────────────────────

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()


#: 컴포넌트 → (제출 상태, 제출 시각 컬럼). 외주가 둘뿐이라 표로 둔다.
_SUBMISSION: dict[str, tuple[Status, str]] = {
    "extract": (Status.EXTRACT_SUBMITTED, "extract_submitted_at"),
    "analyze": (Status.ANALYZE_SUBMITTED, "analyze_submitted_at"),
}

#: 컴포넌트 → (제출 상태, 완료 상태, 산출물 URI 컬럼). 콜백이 결과를 싣고
#: 왔을 때 `resolve_callback()` 이 그 자리에서 전이시키는 데 쓴다 — `_SUBMISSION`
#: 과 짝이다.
_RESOLUTION: dict[str, tuple[Status, Status, str]] = {
    "extract": (Status.EXTRACT_SUBMITTED, Status.EXTRACTED, "extract_uri"),
    "analyze": (Status.ANALYZE_SUBMITTED, Status.ANALYZED, "analyze_uri"),
}


__all__ = ["Progress", "Repository", "SchemaMissing", "connect"]
