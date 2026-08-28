"""`pipeline_run` 상태 기계 — 선점과 전이가 실제로 일어나는 곳

오케스트레이터 소유 테이블 5개 — `job` · `job_file`(원장, 상태 없음) ·
`pipeline_run`(상태를 갖는 유일한 축) · `pipeline_run_target`(상태 없음) ·
`pipeline_run_event`(계보 정본).

⚠️ 이 연결을 워커 스레드에 넘기지 말 것. 스레드는 I/O 만, DB 쓰기는
메인 스레드에서 직렬로 (`stages/runner.py` 참고).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from ardp.app.orchestrator.state import (
    RUN_OPEN,
    RUN_TERMINAL,
    EventStatus,
    Job,
    JobFile,
    JobStatus,
    PipelineRun,
    RunEvent,
    RunStatus,
    RunTarget,
)
from psycopg.rows import dict_row
from psycopg.types.json import Json
from pydantic_settings import BaseSettings, SettingsConfigDict


class ConnectionSettings(BaseSettings):
    """진행 상태 보관소 접속 정보. 소스는 루트 `.env` 하나 (규칙 2).

    기본값 없음 — 계정·호스트·DB 이름이 코드에 박히면 「교체 = `.env` 한 줄」이 거짓.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    pg_dsn: str


#: 단계가 «읽는» 컬럼. DB 행 전부가 아님.
#:
#: 핵심 축 넷이 전부 여기 있음 — `job_id` · `component_id` · `run_id` · `run_type`.
#: `step` 없음 — 단계 신원은 `(component_id, run)` 짝.
#: `run_level` 없음 — `run_type` 이 대체.
RUN_FIELDS = (
    "run_id",
    "job_id",
    "component_id",
    "run",
    "status",
    "run_type",
    "sequence_no",
    "ordinal",
    "callback_token",
    "input_uri",
    "output_uri",
    "result_uri",
    "attempt",
    "component_version",
    "model_version",
    "error",
    "requested_at",
    "created_at",
    "settled_at",
)

_RUN_COLUMNS = ", ".join(f'"{name}"' for name in RUN_FIELDS)
#: `claim` 의 RETURNING 전용. CTE(`picked`)에도 `run_id` 가 있어서 한정하지 않으면
#: 「column reference "run_id" is ambiguous」로 죽음.
_RUN_COLUMNS_QUALIFIED = ", ".join(f'r."{name}"' for name in RUN_FIELDS)

#: `file_count` 는 **컬럼이 아니라 서브쿼리**다. `job` 에 복사해 두면 원장이 바뀌는
#: 순간 조용히 거짓이 되고, 축이 아닌 것(파일)의 집계만 저장되는 모순이 남는다
#: (`OR-D11`). `job_file` 의 `UNIQUE (job_id, ordinal)` 이 이 count 를 인덱스로 받는다.
_JOB_COLUMNS = (
    "j.job_id, j.title, j.status, j.error, j.parameters, j.created_at,"
    " (SELECT count(*) FROM ardp.job_file f WHERE f.job_id = j.job_id) AS file_count,"
    " (SELECT r.result_uri FROM ardp.pipeline_run r"
    "   WHERE r.job_id = j.job_id AND r.run = 'deliver' AND r.status = 'COMPLETED'"
    "   ORDER BY r.settled_at DESC LIMIT 1) AS delivered_uri"
)


class SchemaMissing(RuntimeError):
    """`ardp` 스키마 없음. 조용히 빈 결과를 돌려주지 않음."""


@contextmanager
def connect(dsn: str) -> Iterator[psycopg.Connection]:
    """단계 런 1회가 쓰는 연결. 런이 끝나면 닫음."""
    conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=False)
    try:
        yield conn
    finally:
        conn.close()


def to_run(row: dict[str, Any]) -> PipelineRun:
    """DB 행 → `PipelineRun`.

    - `status` 는 모르는 값이면 죽음. 우리 테이블이므로 마이그레이션 사고
    - `run_type` 은 파싱하지 않음. 값이 계속 늘어나는 설명용 문자열 (`state.RunType`)
    """
    return PipelineRun(
        run_id=str(row["run_id"]),
        job_id=row["job_id"],
        component_id=row["component_id"],
        run=row["run"],
        status=RunStatus(row["status"]),
        run_type=row["run_type"],
        sequence_no=row.get("sequence_no") or 0,
        ordinal=row.get("ordinal") or 0,
        callback_token=row.get("callback_token") or "",
        input_uri=row["input_uri"],
        output_uri=row["output_uri"],
        result_uri=row["result_uri"],
        attempt=row["attempt"],
        component_version=row["component_version"],
        model_version=row["model_version"],
        error=row["error"],
        requested_at=row["requested_at"],
        created_at=row.get("created_at"),
        settled_at=row.get("settled_at"),
    )


def to_job(row: dict[str, Any]) -> Job:
    """DB 행 → `Job`. `file_count` · `delivered_uri` 는 컬럼이 아니라 질의 결과."""
    return Job(
        job_id=int(row["job_id"]),
        title=row["title"],
        status=JobStatus(row["status"]),
        error=row.get("error"),
        parameters=row.get("parameters") or {},
        file_count=int(row["file_count"] or 0),
        delivered_uri=row.get("delivered_uri"),
        created_at=row.get("created_at"),
    )


class Transitions:
    """`pipeline_run` 으로 가는 유일한 통로. 연결을 소유하지 않음."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    # ── ① run 생성 ──────────────────────────────────────────────────

    def open_run(
        self,
        *,
        run_id: str,
        job_id: int,
        component_id: str,
        run: str,
        run_type: str,
        sequence_no: int,
        ordinal: int,
        callback_token: str,
        input_uri: str,
        output_uri: str,
        targets: list[RunTarget],
    ) -> bool:
        """run 을 `REQUESTED` 로 INSERT. 이미 있으면 아무 일도 안 함.

        - `run_id` 가 결정론적 → **중복 방지가 PK 자체.** 두 번 불러도 행은 1개
        - `n-file` 배리어에서 두 콜백이 동시에 와도 여기서 1건으로 접힘
        - **커밋 안 함.** 호출자 담당 — 앞 run 이 끝나는 같은 트랜잭션이어야 함
        """
        row = self._conn.execute(
            """
            INSERT INTO ardp.pipeline_run
                   (run_id, job_id, component_id, run, run_type, sequence_no, ordinal,
                    callback_token, status, input_uri, output_uri)
                 VALUES (%(run_id)s, %(job_id)s, %(component_id)s, %(run)s, %(run_type)s,
                         %(sequence_no)s, %(ordinal)s, %(callback_token)s, %(status)s,
                         %(input_uri)s, %(output_uri)s)
            ON CONFLICT (run_id) DO NOTHING
              RETURNING run_id
            """,
            {
                "run_id": run_id,
                "job_id": job_id,
                "component_id": component_id,
                "run": run,
                "run_type": run_type,
                "sequence_no": sequence_no,
                "ordinal": ordinal,
                "callback_token": callback_token,
                "status": RunStatus.REQUESTED.value,
                "input_uri": input_uri,
                "output_uri": output_uri,
            },
        ).fetchone()
        if row is None:
            return False  # 이미 있음 — 정상

        for target in targets:
            self._conn.execute(
                """
                INSERT INTO ardp.pipeline_run_target (run_id, member_no, target_uri, locator)
                     VALUES (%s, %s, %s, %s)
                ON CONFLICT (run_id, member_no) DO NOTHING
                """,
                (run_id, target.member_no, target.target_uri, target.locator),
            )
        return True

    # ── ② 선점 ──────────────────────────────────────────────────────

    def claim(
        self,
        *,
        limit: int,
        run_ref: str,
        stale_minutes: int,
        component_id: str | None = None,
        run: str | None = None,
    ) -> list[PipelineRun]:
        """보낼 run 선점. **여기서 커밋.** 그게 이 프로토콜의 전부.

        - 선점 표시를 찍고 «1초 안에» DB 잠금 해제. 이후 처리는 `claimed_at` 이 보호
        - 잠금을 처리 내내 쥐면 500행이 오래 잠겨 VACUUM 이 dead tuple 회수 실패,
          490번째에서 죽으면 앞의 489건 전부 롤백
        - **선점 조건이 회수를 겸함** → 별도 청소 작업 불필요
        """
        narrow = ""
        if component_id is not None:
            narrow += " AND component_id = %(component_id)s"
        if run is not None:
            narrow += " AND run = %(run)s"
        rows = self._conn.execute(
            f"""
            WITH picked AS (
                SELECT run_id FROM ardp.pipeline_run
                 WHERE status = %(status)s
                   {narrow}
                   AND (claimed_at IS NULL
                        OR claimed_at < now() - make_interval(mins => %(stale)s))
                 ORDER BY created_at
                 LIMIT %(limit)s
                   FOR UPDATE SKIP LOCKED
            )
            UPDATE ardp.pipeline_run r
               SET claimed_at = now(), claimed_by = %(run_ref)s
              FROM picked p
             WHERE r.run_id = p.run_id
         RETURNING {_RUN_COLUMNS_QUALIFIED}
            """,
            {
                "status": RunStatus.REQUESTED.value,
                "component_id": component_id,
                "run": run,
                "stale": stale_minutes,
                "limit": limit,
                "run_ref": run_ref,
            },
        ).fetchall()
        self._conn.commit()
        return [to_run(r) for r in rows]

    # ── ③ 보냈다 · 되돌린다 ─────────────────────────────────────────

    def mark_running(self, run_id: str, *, engine_run_ref: str | None = None) -> None:
        """202 수신. `attempt` +1 — 「진짜 시도」 한 번을 센 것."""
        row = self._conn.execute(
            """
            UPDATE ardp.pipeline_run
               SET status = %(status)s, running_at = now(), requested_at = now(),
                   attempt = attempt + 1, claimed_at = NULL, claimed_by = NULL
             WHERE run_id = %(run_id)s AND status = %(from)s
         RETURNING attempt, input_uri
            """,
            {
                "status": RunStatus.RUNNING.value,
                "from": RunStatus.REQUESTED.value,
                "run_id": run_id,
            },
        ).fetchone()
        if row is None:
            return
        self.record(
            RunEvent(
                run_id=run_id,
                status=EventStatus.STARTED,
                attempt=row["attempt"],
                input_uri=[row["input_uri"]],
                engine_run_ref=engine_run_ref,
            )
        )

    def release(self, run_id: str) -> None:
        """선점만 해제. 상태도 `attempt` 도 안 건드림.

        일시 신호(`Transient`)가 여기로 옴. 행이 `REQUESTED` 그대로라 되돌릴 것 없음.
        """
        self._conn.execute(
            "UPDATE ardp.pipeline_run SET claimed_at = NULL, claimed_by = NULL WHERE run_id = %s",
            (run_id,),
        )

    def fail(self, run_id: str, *, error: str, max_attempt: int, permanent: bool = False) -> bool:
        """실패를 «센다». 한계 초과면 `FAILED` 확정, 아니면 다시 대기열로.

        - 반환값 = 「확정됐는가」. 이벤트 기록과 `settle_job` 은 호출자가 결정
        - **여기 오는 건 «진짜 고장»뿐** — 4xx · 5xx · 실패 콜백 · 타임아웃.
          연결 거부와 429 는 `Transient` 라 `release()` 로 감
        - `permanent=True` 면 `attempt` 와 무관하게 1회에 확정 (`OR-102`)

        ── `attempt` 를 «여기서» 세는 이유 ────────────────────────────
        - `REQUESTED` 에서 왔으면 202 를 못 받은 것 = `mark_running` 이 안 센 시도
        - `RUNNING` 에서 왔으면 `mark_running` 이 이미 셌으므로 +0
        - 안 그러면 제출 중 실패가 `attempt=0` 인 채로 **영원히** 재시도됨
        """
        row = self._conn.execute(
            """
            UPDATE ardp.pipeline_run
               SET error = %(error)s,
                   claimed_at = NULL, claimed_by = NULL,
                   attempt = attempt
                           + CASE WHEN status = %(requested)s THEN 1 ELSE 0 END,
                   status = CASE
                              WHEN %(permanent)s THEN %(failed)s
                              WHEN attempt
                                 + CASE WHEN status = %(requested)s THEN 1 ELSE 0 END
                                   >= %(limit)s THEN %(failed)s
                              ELSE %(requested)s
                            END,
                   settled_at = CASE
                                  WHEN %(permanent)s
                                    OR attempt
                                     + CASE WHEN status = %(requested)s THEN 1 ELSE 0 END
                                       >= %(limit)s THEN now()
                                  ELSE NULL
                                END
             WHERE run_id = %(run_id)s AND status = ANY(%(open)s)
         RETURNING status
            """,
            {
                "error": error[:4000],
                "limit": max_attempt,
                "permanent": permanent,
                "failed": RunStatus.FAILED.value,
                "requested": RunStatus.REQUESTED.value,
                "open": [s.value for s in RUN_OPEN],
                "run_id": run_id,
            },
        ).fetchone()
        return bool(row and row["status"] == RunStatus.FAILED.value)

    # ── ④ 끝났다 — 콜백이 부른다 ────────────────────────────────────

    def settle(
        self,
        run_id: str,
        *,
        success: bool,
        result_uri: str | None = None,
        component_version: str | None = None,
        model_version: str | None = None,
        error: str | None = None,
        note: dict | None = None,
        max_attempt: int,
    ) -> tuple[str, PipelineRun | None]:
        """콜백 1건 반영. **커밋은 호출자 담당** — 다음 단계 run 생성이 같은 트랜잭션.

        | 반환값 | 뜻 | 콜백에 줄 코드 |
        |---|---|---|
        | `"not_found"` | 모르는 run | 404 |
        | `"already"` | 이미 끝난 run | **200** — 4xx 면 컨테이너가 재시도 |
        | `"completed"` | 전진 | 200 |
        | `"failed"` | 실패 기록 | 200 |

        `note` 는 계약(§2.2)의 「필요정보 기록」. 그대로 `pipeline_run_event.extra` 에 보관.
        """
        row = self._conn.execute(
            f"SELECT {_RUN_COLUMNS} FROM ardp.pipeline_run WHERE run_id = %s FOR UPDATE",
            (run_id,),
        ).fetchone()
        if row is None:
            return "not_found", None

        run = to_run(row)
        if not run.is_open:
            #: 조용히 200. 같은 콜백이 두 번 오는 건 정상(컨테이너 재시도).
            #: 에러를 내면 무한히 두드림.
            return "already", run

        if success:
            self._conn.execute(
                """
                UPDATE ardp.pipeline_run
                   SET status = %(status)s, settled_at = now(), result_uri = %(result)s,
                       component_version = %(cv)s, model_version = %(mv)s,
                       claimed_at = NULL, claimed_by = NULL
                 WHERE run_id = %(run_id)s
                """,
                {
                    "status": RunStatus.COMPLETED.value,
                    "result": result_uri,
                    "cv": component_version,
                    "mv": model_version,
                    "run_id": run_id,
                },
            )
            self.record(
                RunEvent(
                    run_id=run_id,
                    status=EventStatus.SUCCEEDED,
                    attempt=run.attempt,
                    input_uri=[run.input_uri],
                    output_uri=[result_uri] if result_uri else [],
                    component_version=component_version,
                    extra=note or {},
                )
            )
            return "completed", run

        message = error or "컴포넌트가 실패를 알림 (사유 없음)"
        self._conn.execute(
            "UPDATE ardp.pipeline_run SET component_version = %s, model_version = %s"
            " WHERE run_id = %s",
            (component_version, model_version, run_id),
        )
        confirmed = self.fail(run_id, error=message, max_attempt=max_attempt)
        if confirmed:
            self.record(
                RunEvent(
                    run_id=run_id,
                    status=EventStatus.FAILED,
                    attempt=run.attempt,
                    error=message,
                    component_version=component_version,
                    extra=note or {},
                )
            )
        return "failed", run

    def expired(self, *, timeout_minutes: int, limit: int) -> list[PipelineRun]:
        """만료된 run — 콜백 유실을 되돌리는 유일한 장치.

        - 폴링이 없으므로 이게 안 돌면 죽은 run 은 영원히 멈춤
        - **`RUNNING` 만 봄.** `REQUESTED` 는 아직 안 보낸 것 = 차례 대기 중
        """
        rows = self._conn.execute(
            f"""
            SELECT {_RUN_COLUMNS} FROM ardp.pipeline_run
             WHERE status = %(running)s
               AND requested_at < now() - make_interval(mins => %(timeout)s)
             ORDER BY requested_at
             LIMIT %(limit)s
            """,
            {
                "running": RunStatus.RUNNING.value,
                "timeout": timeout_minutes,
                "limit": limit,
            },
        ).fetchall()
        return [to_run(r) for r in rows]

    # ── ⑤ 조회 ──────────────────────────────────────────────────────

    def run(self, run_id: str) -> PipelineRun | None:
        row = self._conn.execute(
            f"SELECT {_RUN_COLUMNS} FROM ardp.pipeline_run WHERE run_id = %s",
            (run_id,),
        ).fetchone()
        return to_run(row) if row else None

    def open_count(self, component_id: str) -> int:
        """그 컴포넌트가 지금 처리 중인 작업 수 — in-flight 예산의 분모.

        - 컴포넌트에 물어볼 필요 없음
        - 단, 그 컴포넌트가 우리 전용일 때만 맞는 계산. 안전망은 컴포넌트의 429
        """
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.pipeline_run WHERE component_id = %s AND status = %s",
            (component_id, RunStatus.RUNNING.value),
        ).fetchone()
        return int(row["n"])

    def lock_stage(self, job_id: int, component_id: str, run: str) -> None:
        """그 Job 의 그 단계 «배리어 판정»을 직렬화. 트랜잭션이 끝나면 자동 해제.

        ── 이 잠금이 필요한 이유 — 판정이 «남의 미커밋»에 걸린다 ────────
        형제 3건의 콜백이 각자 다른 연결로 동시에 들어오면, READ COMMITTED 에서는
        서로의 아직 «안 커밋된» `COMPLETED` 를 못 본다. 그래서 셋 다
        「아직 형제가 남았다」로 판정하고 **아무도 배리어를 안 연다.**
        run 은 전부 `COMPLETED` 인데 다음 단계가 없는 Job — 조용한 정지다.
        실제 Postgres 로 재현됐다 (`OR-204`).

        조건부 UPDATE 로는 못 막는다. 그것이 답하는 것은 「이 행이 아직 열려 있나」이고,
        여기서 묻는 것은 **「형제가 전부 닫혔나」**라 행 하나의 문제가 아니다.

        ── 행 잠금이 아니라 advisory 인 이유 ──────────────────────────
        형제 행들을 `FOR UPDATE` 로 잡으면 각 콜백이 «자기 행»을 이미 쥔 채
        남의 행을 기다려 교착이 난다. advisory 는 하나뿐이라 순환이 없다.

        경합 범위는 「같은 Job 의 같은 단계」뿐이고, 쥐는 시간은 count 한 번이다.
        """
        self._conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"{job_id}:{component_id}:{run}",),
        )

    def open_count_in_job(self, job_id: int, component_id: str, run: str) -> int:
        """그 Job 의 그 단계에서 «아직 안 끝난» run 수 — `n-file` 배리어 판정.

        **`lock_stage()` 를 먼저 부른 뒤에 세야 맞는 값이다** — 안 그러면 남의
        미커밋 전이를 못 보고 전원이 「아직 남았다」로 답한다.
        """
        row = self._conn.execute(
            """
            SELECT count(*) AS n FROM ardp.pipeline_run
             WHERE job_id = %s AND component_id = %s AND run = %s AND status = ANY(%s)
            """,
            (job_id, component_id, run, [s.value for s in RUN_OPEN]),
        ).fetchone()
        return int(row["n"])

    def completed_targets(self, job_id: int, component_id: str, run: str) -> list[RunTarget]:
        """그 Job 의 그 단계에서 «성공한» run 들의 대상 전부 — `n-file` 의 재료.

        `ordinal` 을 원장 순서로 다시 매김 — 묶음 안의 순번은 원장 순번과 다름.
        """
        rows = self._conn.execute(
            """
            SELECT t.target_uri, t.locator
              FROM ardp.pipeline_run r
              JOIN ardp.pipeline_run_target t ON t.run_id = r.run_id
             WHERE r.job_id = %s AND r.component_id = %s AND r.run = %s
               AND r.status = %s
             ORDER BY r.ordinal, t.member_no
            """,
            (job_id, component_id, run, RunStatus.COMPLETED.value),
        ).fetchall()
        #: 묶음 안의 자리는 «여기서» 다시 매긴다 — 앞 단계와 다른 묶음이다.
        return [
            RunTarget(run_id="", member_no=i, target_uri=r["target_uri"], locator=r["locator"])
            for i, r in enumerate(rows)
        ]

    def pending(self, component_id: str, run: str) -> bool:
        """그 단계 대기열이 비지 않았는가 — 센서가 이것만 보고 런을 띄움."""
        row = self._conn.execute(
            "SELECT 1 FROM ardp.pipeline_run"
            " WHERE component_id = %s AND run = %s AND status = %s LIMIT 1",
            (component_id, run, RunStatus.REQUESTED.value),
        ).fetchone()
        return row is not None

    def queue_depth(self) -> list[tuple[str, str, str, int]]:
        """`(component_id, run, status, 건수)` — `__main__ status` 의 재료.

        관측 대상은 「살아 있는 run 의 수」. 그 수가 안 줄면 그게 유일한 신호.
        """
        rows = self._conn.execute(
            "SELECT component_id, run, status, count(*) AS n FROM ardp.pipeline_run"
            " GROUP BY component_id, run, status ORDER BY component_id, run, status"
        ).fetchall()
        return [(r["component_id"], r["run"], r["status"], int(r["n"])) for r in rows]

    def runs_of_job(
        self,
        job_id: int,
        *,
        component_id: str | None = None,
        status: str | None = None,
        limit: int = 500,
    ) -> list[PipelineRun]:
        """Job 의 run 목록 (`OR-IF-005`). 필터는 선택."""
        narrow = ""
        if component_id is not None:
            narrow += " AND component_id = %(component_id)s"
        if status is not None:
            narrow += " AND status = %(status)s"
        rows = self._conn.execute(
            f"""
            SELECT {_RUN_COLUMNS} FROM ardp.pipeline_run
             WHERE job_id = %(job_id)s {narrow}
             ORDER BY sequence_no, ordinal, created_at
             LIMIT %(limit)s
            """,
            {
                "job_id": job_id,
                "component_id": component_id,
                "status": status,
                "limit": limit,
            },
        ).fetchall()
        return [to_run(r) for r in rows]

    def stage_counts(self, job_id: int) -> dict[tuple[str, str], dict[str, int]]:
        """`(component_id, run)` → 상태별 건수. 5단계 진행의 재료 (`OR-206`).

        **저장하지 않는다.** 진행은 표 × 이 집계로 «조회 때» 만듦.
        """
        rows = self._conn.execute(
            "SELECT component_id, run, status, count(*) AS n FROM ardp.pipeline_run"
            " WHERE job_id = %s GROUP BY component_id, run, status",
            (job_id,),
        ).fetchall()
        out: dict[tuple[str, str], dict[str, int]] = {}
        for r in rows:
            out.setdefault((r["component_id"], r["run"]), {})[r["status"]] = int(r["n"])
        return out

    # ── ⑥ Job 생애 ─────────────────────────────────────────────────

    def create_job(
        self,
        *,
        title: str,
        parameters: dict | None,
        files: list[JobFile],
    ) -> int:
        """Job 을 `DRAFT` 로 만들고 대상 원장을 같이 넣음 (`OR-IF-003`).

        - `DRAFT` 가 기본 — 저장만 하고 닫은 Job 이 밤사이 혼자 돌면 안 됨
        - `job_file.ordinal` 은 호출자가 준 값. **`run_id` 재료라 고정이어야 함**
        - **건수를 `job` 에 안 적음** — 원장을 세면 나오는 값이고, 복사해 두면
          원장이 바뀌는 순간 갈린다
        - `parameters` 는 **해석하지 않고 보관.** 컴포넌트로 그대로 넘어감
        """
        row = self._conn.execute(
            """
            INSERT INTO ardp.job (title, status, parameters)
                 VALUES (%s, %s, %s)
              RETURNING job_id
            """,
            (title, JobStatus.DRAFT.value, Json(parameters or {})),
        ).fetchone()
        job_id = int(row["job_id"])
        for f in files:
            self._conn.execute(
                """
                INSERT INTO ardp.job_file
                       (job_id, ordinal, source_uri, source_version, scan_file_id)
                     VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (job_id, ordinal) DO NOTHING
                """,
                (job_id, f.ordinal, f.source_uri, f.source_version, f.scan_file_id),
            )
        return job_id

    def start_job(self, job_id: int) -> bool:
        """`DRAFT` → `RUNNING` (`OR-IF-004`). 조건부 UPDATE 라 두 번 눌러도 1행."""
        row = self._conn.execute(
            "UPDATE ardp.job SET status = %s, status_changed_at = now()"
            " WHERE job_id = %s AND status = %s RETURNING job_id",
            (JobStatus.RUNNING.value, job_id, JobStatus.DRAFT.value),
        ).fetchone()
        return row is not None

    def job(self, job_id: int) -> Job | None:
        row = self._conn.execute(
            f"SELECT {_JOB_COLUMNS} FROM ardp.job j WHERE j.job_id = %s", (job_id,)
        ).fetchone()
        return to_job(row) if row else None

    def jobs_to_plan(self, *, limit: int) -> list[int]:
        """시작해야 할 Job 의 `job_id` 목록.

        조건: `status = RUNNING` 인데 `pipeline_run` 이 **0건**.

        `DRAFT` 는 제외 — 사용자가 「시작」을 눌러야 `RUNNING`.
        대상 0건인 Job 이 여기 영구히 남지 않도록 `abort_job()` 이 닫음 (`OR-103`).
        """
        rows = self._conn.execute(
            """
            SELECT j.job_id FROM ardp.job j
             WHERE j.status = %(running)s
               AND NOT EXISTS (
                   SELECT 1 FROM ardp.pipeline_run r WHERE r.job_id = j.job_id
               )
             ORDER BY j.created_at
             LIMIT %(limit)s
            """,
            {"running": JobStatus.RUNNING.value, "limit": limit},
        ).fetchall()
        return [int(r["job_id"]) for r in rows]

    def settle_job(self, job_id: int) -> bool:
        """Job 의 run 이 전부 terminal 이면 `DONE` 으로 닫음. 닫았으면 `True`.

        - **커밋 안 함.** 콜백 트랜잭션에 같이 실림
        - 조건부 UPDATE 라 두 콜백이 동시에 불러도 1행만 바뀜
        - 이게 없으면 Job 이 영원히 `RUNNING` — 화면은 멀쩡한데 끝난 줄 아무도 모름
        - **부르는 곳은 run 이 terminal 이 되는 네 자리뿐** (`OR-101`)
        """
        row = self._conn.execute(
            """
            UPDATE ardp.job
               SET status = %(done)s, status_changed_at = now()
             WHERE job_id = %(job_id)s
               AND status = %(running)s
               AND NOT EXISTS (
                   SELECT 1 FROM ardp.pipeline_run r
                    WHERE r.job_id = %(job_id)s AND r.status <> ALL(%(terminal)s)
               )
         RETURNING job_id
            """,
            {
                "done": JobStatus.DONE.value,
                "running": JobStatus.RUNNING.value,
                "job_id": job_id,
                "terminal": [s.value for s in RUN_TERMINAL],
            },
        ).fetchone()
        return row is not None

    def abort_job(self, job_id: int, reason: str) -> bool:
        """Job 을 `FAILED` 로 닫고 사유를 남김. 조건부 UPDATE 라 두 번 불러도 1행.

        쓰는 곳 둘 — 대상 0건(`OR-103`) · `deliver` 목적지 없음(`OR-203`).
        둘 다 「성공도 실패도 아니지만 열어 둘 이유가 없음」.
        """
        row = self._conn.execute(
            """
            UPDATE ardp.job
               SET status = %(failed)s, error = %(reason)s, status_changed_at = now()
             WHERE job_id = %(job_id)s AND status = %(running)s
         RETURNING job_id
            """,
            {
                "failed": JobStatus.FAILED.value,
                "reason": reason[:4000],
                "job_id": job_id,
                "running": JobStatus.RUNNING.value,
            },
        ).fetchone()
        return row is not None

    def targets(self, run_id: str) -> list[RunTarget]:
        """run 의 «구성». 해석 방법은 그 run 의 `run_type` 이 정한다."""
        rows = self._conn.execute(
            "SELECT run_id, member_no, target_uri, locator FROM ardp.pipeline_run_target"
            " WHERE run_id = %s ORDER BY member_no",
            (run_id,),
        ).fetchall()
        return [
            RunTarget(
                run_id=str(r["run_id"]),
                member_no=r["member_no"],
                target_uri=r["target_uri"],
                locator=r["locator"],
            )
            for r in rows
        ]

    def job_files(self, job_id: int) -> list[JobFile]:
        """Job 의 대상 원장. `ordinal` 이 `run_id` 재료이므로 그 순서로 정렬.

        **부르는 곳은 `plan_job()` 하나.** 콜백 경로에서 부르면 Job 하나에
        `O(파일 수 × 콜백 수)` 가 됨 — `pipeline_run.ordinal` 이 그것을 대신함 (`OR-104`).
        """
        rows = self._conn.execute(
            "SELECT job_file_id, job_id, ordinal, source_uri, source_version, scan_file_id"
            " FROM ardp.job_file WHERE job_id = %s ORDER BY ordinal",
            (job_id,),
        ).fetchall()
        return [
            JobFile(
                job_file_id=r["job_file_id"],
                job_id=r["job_id"],
                ordinal=r["ordinal"],
                source_uri=r["source_uri"],
                source_version=r["source_version"],
                scan_file_id=r["scan_file_id"],
            )
            for r in rows
        ]

    # ── ⑦ 계보 ──────────────────────────────────────────────────────

    def record(self, event: RunEvent) -> None:
        """**커밋 안 함.** 전이와 한 트랜잭션이어야 함.

        이 테이블이 계보 정본. 엔진을 지워도 계보는 남아야 함.
        """
        self._conn.execute(
            """
            INSERT INTO ardp.pipeline_run_event
                   (run_id, attempt, status, input_uri, output_uri,
                    component_version, policy_version, engine_run_ref, error, extra)
                 VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                event.run_id,
                event.attempt,
                event.status.value,
                Json(event.input_uri),
                Json(event.output_uri),
                event.component_version,
                event.policy_version,
                event.engine_run_ref,
                event.error,
                Json(event.extra),
            ),
        )

    def events(self, run_id: str) -> list[RunEvent]:
        rows = self._conn.execute(
            """
            SELECT run_id, attempt, status, input_uri, output_uri,
                   component_version, policy_version, engine_run_ref,
                   error, extra, occurred_at
              FROM ardp.pipeline_run_event
             WHERE run_id = %s
             ORDER BY occurred_at, event_id
            """,
            (run_id,),
        ).fetchall()
        return [
            RunEvent(
                run_id=str(r["run_id"]),
                attempt=r["attempt"],
                status=EventStatus(r["status"]),
                input_uri=r["input_uri"] or [],
                output_uri=r["output_uri"] or [],
                component_version=r["component_version"],
                policy_version=r["policy_version"],
                engine_run_ref=r["engine_run_ref"],
                error=r["error"],
                extra=r["extra"] or {},
                occurred_at=r["occurred_at"],
            )
            for r in rows
        ]

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()


__all__ = [
    "RUN_FIELDS",
    "ConnectionSettings",
    "SchemaMissing",
    "Transitions",
    "connect",
    "to_job",
    "to_run",
]
