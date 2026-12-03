"""`ardp.orc_run` 상태 기계 — 선점과 전이가 실제로 일어나는 곳

오케스트레이터 소유 테이블 5개 — 카탈로그 셋(`component` · `component_module` ·
`run_type`) · `job` · **`run`(상태를 갖는 유일한 축이자 «이력»)**.

**재시도는 «새 행»이다** (PK = `(run_id, attempt_seq)`). 그래서

- `fail()` = 지금 시도를 닫고, 한계 안이면 **다음 시도 행을 INSERT** — 그 행이 곧
  재제출 대기열이다. 재제출 코드를 따로 쓰지 않는다
- 시도 이력은 run 행이 그대로 말한다 — 「몇 번째 시도가 무엇을 했나」
- **실행 «사이»의 계보는 `orc_run_edge` 다** (ddl/007) — 「이 run 은 어느 run 의
  산출물을 먹었나」. 다음 run 을 INSERT 하는 그 트랜잭션에서 `link_inputs()` 가
  같이 쓰고, 자식이 재시도되면 `fail()` 이 새 시도로 복사한다
- 「한 run 에 열린 시도는 최대 하나」는 부분 유니크 인덱스가 지킨다
  (`run_one_open_attempt_idx`)
- 전이(`mark_running` · `release` · `fail` · `settle`)는 `attempt_seq` 를 받으면
  **그 시도만** 옮긴다 — 시도 1 의 늦은 콜백이 시도 2 를 닫지 못하게 하는 울타리

⚠️ 이 연결을 워커 스레드에 넘기지 말 것. 스레드는 I/O 만, DB 쓰기는
메인 스레드에서 직렬로 (`stages/runner.py` 참고).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Json
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..stages.table import as_arrays, first_stage, stages_of
from ..stages.timing import STEP_STAGES
from ..state import (
    RUN_ACTIVE,
    RUN_OPEN,
    RUN_TERMINAL,
    Hold,
    Job,
    JobConnection,
    JobStatus,
    JobVersion,
    Run,
    RunEdge,
    RunStatus,
)


class ConnectionSettings(BaseSettings):
    """진행 상태 보관소 접속 정보. 소스는 루트 `.env` 하나 (규칙 2).

    기본값 없음 — 계정·호스트·DB 이름이 코드에 박히면 「교체 = `.env` 한 줄」이 거짓.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    pg_dsn: str


#: 단계가 «읽는» 컬럼. `ardp.orc_run` 의 행 전부다 — 이 테이블이 곧 이력이라 버릴 것이 없다.
#:
#: 핵심 축 넷이 전부 여기 있음 — `job_id` · `module_id`(→component) · `run_id` · `run_type`.
#: `step` · `sequence_no` 없음 — 단계 신원은 `(component_nm, module_nm)` 짝이고 코드 표가 앎.
#: `callback_token` 없음 — 저장하지 않고 검증할 때 다시 계산 (identity.py).
#: `attempt` 카운터 없음 — **시도가 행이다.** `attempt_seq` 가 몇 번째인지 말한다.
RUN_FIELDS = (
    "run_id",
    "attempt_seq",
    "job_id",
    "module_id",
    "run_type",
    "input_uri",
    "input_name",
    "output_uri",
    "status",
    "status_msg",
    #: 등록 시점에 굳힌 접속 정보 사본. 커넥터 단계만 채워지고 나머지는 NULL 이다.
    "job_connection_id",
    "created_at",
    "requested_at",
    "completed_at",
    #: 007 — 이 시도를 처리한 버전 · 백필이 준 한계 · 이 시도를 연 엔진 실행.
    "component_version",
    "retry_limit",
    "backfill_engine_run_id",
    #: 010 — 이 시도를 «보낸» 엔진 실행 (claim 이 찍는다).
    "dispatch_engine_run_id",
    #: 012 — 재실행 API 가 이 시도를 열었을 때 그 요청자.
    "reopened_by",
    #: 017 — 이 run 이 다루는 문서(수집 run_id). 1-file 단계만 값을 갖는다.
    "doc_id",
    #: 020 — 이 시각 전에는 선점하지 않는다 (백오프).
    "not_before",
)

_RUN_COLUMNS = ", ".join(f'r."{name}"' for name in RUN_FIELDS)

#: 「지금 집을 수 있다」의 조건 — **한 벌**이다 (docs/design/0003 §5.1).
#: `claim()` · `pending()` · `queue_counts()` · `queue_next()` 가 같은 문자열을 쓴다. 갈리면
#: 화면의 `waiting` 과 실제로 집히는 수가 달라지고, 그것은 돌려 봐야 안다.
#: 별칭 `r` = orc_run. 파라미터 `status` · `stale` 는 호출자가 같이 준다.
_CLAIMABLE = """
    r.status = %(status)s
    AND (r.requested_at IS NULL
         OR r.requested_at < now() - make_interval(mins => %(stale)s))
    AND (r.not_before IS NULL OR r.not_before <= now())
    AND NOT EXISTS (SELECT 1 FROM ardp.orc_job_hold h
                     WHERE h.job_id = r.job_id
                       AND (h.module_id IS NULL OR h.module_id = r.module_id))
    AND NOT EXISTS (
        SELECT 1 FROM ardp.orc_run_edge e
        CROSS JOIN LATERAL (
            SELECT p.status FROM ardp.orc_run p
             WHERE p.run_id = e.parent_run_id ORDER BY p.attempt_seq DESC LIMIT 1
        ) parent
        WHERE e.child_run_id = r.run_id AND e.child_attempt_seq = r.attempt_seq
          AND parent.status <> 'COMPLETED'
    )
"""

#: 보류 «만» 보는 조각 — `queue_counts()` 의 `held` 와 `held_run_ids()`(전송 직전 확인).
_HELD = """
    EXISTS (SELECT 1 FROM ardp.orc_job_hold h
             WHERE h.job_id = r.job_id
               AND (h.module_id IS NULL OR h.module_id = r.module_id))
"""


def _info_number(*path: str) -> str:
    """`latest.info` 의 그 자리가 수일 때만 수로 꺼내는 SQL 조각. 아니면 `NULL`.

    `path` 는 코드에 적은 상수다 — 바깥에서 온 값을 넣지 않는다.
    """
    at = "{" + ",".join(path) + "}"
    return (
        f"CASE WHEN jsonb_typeof(l.info #> '{at}') = 'number' THEN (l.info #>> '{at}')::numeric END"
    )


def _info_items(kind: str) -> str:
    """의미 분석 콜백의 `chunks[].items[]` 중 그 `type` 의 수. `chunks` 가 없으면 `NULL`."""
    return (
        "CASE WHEN jsonb_typeof(l.info -> 'chunks') = 'array' THEN jsonb_array_length("
        f"jsonb_path_query_array(l.info, '$.chunks[*].items[*] ? (@.type == \"{kind}\")'))"
        " END"
    )


#: 간선 한 줄을 읽는 자리는 이 하나다.
_EDGE_COLUMNS = """
    SELECT job_id, parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq, input_uri
      FROM ardp.orc_run_edge
"""

#: 이름 붙은 행 — 조회 계열이 쓴다. `component_id`(경로 한 칸)와 이름 둘은
#: 컬럼이 아니라 **조인 결과**다. run 은 `module_id` 만 가리킨다.
_RUN_VIEW = f"""
    SELECT {_RUN_COLUMNS}, c.component_id, c.component_nm, m.module_nm
      FROM ardp.orc_run r
      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
      JOIN ardp.orc_component c ON c.component_id = m.component_id
"""

#: run_id 하나의 «지금» — 시도 중 가장 최신 행.
_LATEST = f"""
    SELECT DISTINCT ON (r.run_id)
           {_RUN_COLUMNS}, c.component_id, c.component_nm, m.module_nm
      FROM ardp.orc_run r
      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
      JOIN ardp.orc_component c ON c.component_id = m.component_id
"""


@dataclass(frozen=True, slots=True)
class ModuleRef:
    """카탈로그 한 줄 — 「어느 컴포넌트의 어느 API 인가」."""

    module_id: int
    module_nm: str
    component_id: int
    component_nm: str


@dataclass(frozen=True, slots=True)
class ScanRef:
    """커넥터의 `ardp.con_scans` 한 줄 중 **등록이 실제로 읽는 것만**.

    남의 테이블이므로 컬럼을 다 끌어오지 않는다. 여기 없는 컬럼은 저쪽이
    자유롭게 바꿔도 우리가 안 깨진다.
    """

    scan_id: int
    status: str
    #: 이 스캔이 어느 커넥션을 봤나. 사본을 뜰 대상이다.
    connection_id: int
    #: 그 커넥션이 원천용인가. `source` 가 아니면 등록을 거절한다 — 적재용으로
    #: 등록한 곳을 훑어서 수집 대상으로 삼는 일을 여기서 막는다.
    connection_direction_type: str
    #: 선택된 항목 수. 0 이면 등록을 거절한다 — 대상 없는 Job 은 열어 둘 이유가 없다.
    selected_count: int


@dataclass(frozen=True, slots=True)
class ConnectionRef:
    """커넥터의 `ardp.con_connections` 한 줄 중 **목적지 검사가 실제로 읽는 것만**.

    `ScanRef` 와 같은 이유로 컬럼을 다 끌어오지 않는다. 남의 테이블이라, 여기 없는
    컬럼은 저쪽이 자유롭게 바꿔도 우리가 안 깨진다.
    """

    connection_id: int
    name: str
    connection_type: str
    direction_type: str


@dataclass(frozen=True, slots=True)
class JobProgress:
    """Job 하나의 진행. 질의가 만든 것을 그대로 담는다 — 계산이 여기 없다.

    `stages` 원소는 `id` · `status` · `percent` · `counts` 다. 목록 행은 `counts` 와
    `percent` 를 떼고 나가고(`api._brief`) 상세는 전부 나간다. 카드가 그리는 것은
    단계 이름과 상태 아이콘이고, 상태별 run 수는 펼쳤을 때만 쓰이기 때문.

    파이썬에서 한 번 더 접지 않는 이유는, 접으면 규칙이 두 곳에 생기고 어느 쪽이
    화면에 나가는지 읽는 사람이 알 수 없게 되기 때문.
    """

    file_count: int
    percent: int
    current_stage: str | None
    failed_files: int
    stages: list[dict[str, Any]]


#: 사본을 읽는 자리는 이 한 줄뿐이다. 컬럼을 늘리면 여기만 고친다.
_JOB_CONNECTION_COLUMNS = """
    SELECT job_connection_id, job_id, direction_type, origin_connection_id,
           connection_nm, connection_type, config, secret
      FROM ardp.orc_job_connection
"""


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


def elapsed_seconds(started_at: datetime | None, finished_at: datetime | None) -> int | None:
    """두 시각의 차이를 초 단위로 버림. 어느 한쪽이 없으면 `None`."""
    if started_at is None or finished_at is None:
        return None
    return int((finished_at - started_at).total_seconds())


def to_run(row: dict[str, Any]) -> Run:
    """DB 행 → `Run`.

    - `status` 는 모르는 값이면 죽음. 우리 테이블이므로 마이그레이션 사고
    - `run_type` 은 파싱하지 않음. 값이 계속 늘어나는 설명용 문자열 (`state.RunType`)
    - 이름 둘은 조인이 없으면 빈 값 — 채우는 것은 호출자 담당 (`claim` 참고)
    """
    return Run(
        run_id=str(row["run_id"]),
        attempt_seq=row["attempt_seq"],
        job_id=row["job_id"],
        module_id=row["module_id"],
        status=RunStatus(row["status"]),
        run_type=row["run_type"],
        input_uri=row["input_uri"],
        input_name=row.get("input_name"),
        output_uri=row.get("output_uri"),
        status_msg=row.get("status_msg"),
        job_connection_id=row.get("job_connection_id"),
        component_id=row.get("component_id") or 0,
        component_nm=row.get("component_nm") or "",
        module_nm=row.get("module_nm") or "",
        requested_at=row.get("requested_at"),
        created_at=row.get("created_at"),
        completed_at=row.get("completed_at"),
        component_version=row.get("component_version"),
        retry_limit=row.get("retry_limit"),
        backfill_engine_run_id=row.get("backfill_engine_run_id"),
        dispatch_engine_run_id=row.get("dispatch_engine_run_id"),
        reopened_by=row.get("reopened_by"),
        doc_id=str(row["doc_id"]) if row.get("doc_id") is not None else None,
        not_before=row.get("not_before"),
    )


def passed_msg(adopt: Run) -> str:
    """패스한 시도의 `status_msg` — 무엇을 채택했나. 화면이 이 접두어로 «패스»를 가른다."""
    return f"{PASSED_PREFIX} {adopt.run_id}#{adopt.attempt_seq}"


#: 패스 시도의 `status_msg` 접두어. 상태는 `COMPLETED` 라 이것이 «패스였다»의 유일한 표시다.
PASSED_PREFIX = "PASSED ←"


def to_hold(row: dict[str, Any]) -> Hold:
    return Hold(
        job_id=int(row["job_id"]),
        module_id=int(row["module_id"]) if row.get("module_id") is not None else None,
        held_at=row.get("held_at"),
        held_by=row.get("held_by"),
        reason=row.get("reason"),
    )


def to_edge(row: dict[str, Any]) -> RunEdge:
    return RunEdge(
        job_id=int(row["job_id"]),
        parent_run_id=str(row["parent_run_id"]),
        parent_attempt_seq=int(row["parent_attempt_seq"]),
        child_run_id=str(row["child_run_id"]),
        child_attempt_seq=int(row["child_attempt_seq"]),
        input_uri=row["input_uri"],
    )


def to_job(row: dict[str, Any]) -> Job:
    return Job(
        job_id=int(row["job_id"]),
        title=row["title"],
        status=JobStatus(row["status"]),
        status_msg=row.get("status_msg"),
        parameters=row.get("parameters") or {},
        created_at=row.get("created_at"),
        supersedes_job_id=(
            int(row["supersedes_job_id"]) if row.get("supersedes_job_id") is not None else None
        ),
        priority=int(row.get("priority") or 0),
        rerun_to_stage=row.get("rerun_to_stage"),
        rerun_started_at=row.get("rerun_started_at"),
        standby_stages=tuple(row.get("standby_stages") or ()),
        review_stages=tuple(row.get("review_stages") or ()),
    )


def to_job_version(row: dict[str, Any]) -> JobVersion:
    return JobVersion(
        job_id=int(row["job_id"]),
        title=row["title"],
        status=JobStatus(row["status"]),
        supersedes_job_id=(
            int(row["supersedes_job_id"]) if row.get("supersedes_job_id") is not None else None
        ),
        created_at=row.get("created_at"),
        published_at=row.get("published_at"),
        destination=row.get("destination"),
    )


def to_job_connection(row: dict[str, Any]) -> JobConnection:
    """DB 행 → `JobConnection`. `config` 와 `secret` 은 해석하지 않고 그대로 나른다."""
    return JobConnection(
        job_connection_id=int(row["job_connection_id"]),
        job_id=int(row["job_id"]),
        direction_type=str(row["direction_type"]),
        connection_nm=str(row["connection_nm"]),
        connection_type=str(row["connection_type"]),
        config=row.get("config") or {},
        secret=row.get("secret"),
        origin_connection_id=row.get("origin_connection_id"),
    )


class Transitions:
    """`ardp.orc_run` 으로 가는 유일한 통로. 연결을 소유하지 않음."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    # ── ⓪ 카탈로그 ──────────────────────────────────────────────────

    def module(self, component_nm: str, module_nm: str) -> ModuleRef | None:
        """`(component_nm, module_nm)` 짝 → 카탈로그 한 줄. 없으면 `None`.

        코드의 `PIPELINE` 표가 이름 짝을 주고, run 이 가리킬 `module_id` 는
        여기서 얻는다 — bigserial 이라 코드에 박아 둘 수 없다.
        """
        row = self._conn.execute(
            """
            SELECT m.module_id, m.module_nm, c.component_id, c.component_nm
              FROM ardp.orc_component_module m
              JOIN ardp.orc_component c ON c.component_id = m.component_id
             WHERE c.component_nm = %s AND m.module_nm = %s AND m.is_enabled
            """,
            (component_nm, module_nm),
        ).fetchone()
        if row is None:
            return None
        return ModuleRef(
            module_id=int(row["module_id"]),
            module_nm=row["module_nm"],
            component_id=int(row["component_id"]),
            component_nm=row["component_nm"],
        )

    def component_version(self, component_id: int) -> str | None:
        """카탈로그가 마지막으로 들은 그 컴포넌트의 판. 들은 적 없으면 `None`."""
        row = self._conn.execute(
            "SELECT version FROM ardp.orc_component WHERE component_id = %s", (component_id,)
        ).fetchone()
        return row["version"] if row else None

    def note_component_version(self, component_id: int, version: str | None) -> None:
        """콜백·health 가 알려 준 버전을 카탈로그에 갱신 — 버전의 자리는 여기 하나."""
        if not version:
            return
        self._conn.execute(
            "UPDATE ardp.orc_component SET version = %s, updated_at = now()"
            " WHERE component_id = %s AND version IS DISTINCT FROM %s",
            (version, component_id, version),
        )

    # ── ① run 등록 ──────────────────────────────────────────────────

    def open_run(
        self,
        *,
        run_id: str,
        job_id: int,
        module_id: int,
        run_type: str,
        input_uri: str,
        status: RunStatus = RunStatus.REQUESTED,
        job_connection_id: int | None = None,
        doc_id: str | None = None,
    ) -> bool:
        """1차 시도 행을 INSERT. 이미 있으면 아무 일도 안 함.

        - `run_id` 가 결정론적 → **중복 방지가 PK 자체.** 두 번 불러도 행은 1개
        - `n-file` 배리어에서 두 콜백이 동시에 와도 여기서 1건으로 접힘
        - Job 생성은 `REGISTERED` 로(대상 목록), 다음 단계 잇기는 `REQUESTED` 로
        - `doc_id` 는 1-file 단계만 준다 — 앞 run 의 값이다 (017). n-file 은 `None`
        - **커밋 안 함.** 호출자 담당 — 앞 run 이 끝나는 같은 트랜잭션이어야 함
        """
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, job_connection_id, doc_id)
                 VALUES (%(run_id)s, 1, %(job_id)s, %(module_id)s,
                         %(run_type)s, %(status)s, %(input_uri)s, %(job_connection_id)s,
                         %(doc_id)s)
            ON CONFLICT DO NOTHING
              RETURNING run_id
            """,
            {
                "run_id": run_id,
                "job_id": job_id,
                "module_id": module_id,
                "run_type": run_type,
                "status": status.value,
                "input_uri": input_uri,
                #: 목적지로 보내는 단계만 채운다. 그 밖의 다음 단계는 우리 스토리지를 읽으므로 없다.
                "job_connection_id": job_connection_id,
                "doc_id": doc_id,
            },
        ).fetchone()
        return row is not None

    def activate(self, job_id: int) -> int:
        """Job 시작 — `REGISTERED` 인 run 을 대기열(`REQUESTED`)로. 옮긴 수 반환."""
        cursor = self._conn.execute(
            "UPDATE ardp.orc_run SET status = %s WHERE job_id = %s AND status = %s",
            (RunStatus.REQUESTED.value, job_id, RunStatus.REGISTERED.value),
        )
        return cursor.rowcount

    # ── ② 선점 ──────────────────────────────────────────────────────

    def claim(
        self,
        module: ModuleRef,
        *,
        limit: int,
        stale_minutes: int,
        dispatch_engine_run_id: str | None = None,
    ) -> list[Run]:
        """보낼 run 선점. **여기서 커밋.** 그게 이 프로토콜의 전부.

        - 선점 표시(`requested_at`)를 찍고 «1초 안에» DB 잠금 해제
        - `dispatch_engine_run_id` 는 «이 집기»를 수행하는 엔진 실행 — 같은 UPDATE 에서
          `dispatch_engine_run_id` 로 찍힌다. 우리 run 과 엔진 run 을 잇는 유일한 기록 (010)
        - `REQUESTED + requested_at` = 「집었다」. 만료되면 다시 집힌다 —
          **선점 조건이 회수를 겸함** → 별도 청소 작업 불필요 (schema 참고)
        - 잠금을 처리 내내 쥐면 500행이 오래 잠겨 VACUUM 이 dead tuple 회수 실패,
          490번째에서 죽으면 앞의 489건 전부 롤백
        """
        #: 012 — 정책은 여기 두 줄이다. `_CLAIMABLE` 이 보류를 거르고, 정렬이 우선순위를
        #: 본다. Job 을 조인하는 이유는 `priority` 가 Job 의 컬럼이라서다 — run 에 복사해
        #: 두면 우선순위를 바꿀 때 수천 행을 고쳐야 한다. `FOR UPDATE OF r` 로 run 행만 잠근다.
        #:
        #: 020 — **같은 우선순위 안에서는 Job 마다 돌아가며 집는다** (설계 0008 R3). 정렬이
        #: `created_at` 뿐이면 파일 1만 개 Job 이 뒤에 온 작은 Job 을 다 막는다. Job 마다 자기 안의
        #: 순번(`rn`)을 매기고 «우선순위 → 순번» 으로 집는다 — 1번끼리, 2번끼리 … 우선순위 층은
        #: 그대로라 높은 Job 이 먼저인 것은 같다. 창 함수는 `FOR UPDATE` 와 한 단계에 못 두므로
        #: 순번은 잠그지 않는 CTE 에서, 잠금은 바깥에서 건다. Job 마다 `LIMIT` 을 먼저 걸어
        #: 10만 행을 다 정렬하지 않는다.
        rows = self._conn.execute(
            f"""
            WITH jobs AS (
                SELECT DISTINCT r.job_id
                  FROM ardp.orc_run r
                 WHERE r.module_id = %(module_id)s AND {_CLAIMABLE}
            ),
            ranked AS (
                SELECT c.run_id, c.attempt_seq, c.created_at, c.rn, j.priority
                  FROM jobs
                  JOIN ardp.orc_job j ON j.job_id = jobs.job_id
                 CROSS JOIN LATERAL (
                       SELECT r.run_id, r.attempt_seq, r.created_at,
                              row_number() OVER (ORDER BY r.created_at, r.run_id) AS rn
                         FROM ardp.orc_run r
                        WHERE r.job_id = jobs.job_id
                          AND r.module_id = %(module_id)s AND {_CLAIMABLE}
                        ORDER BY r.created_at, r.run_id
                        LIMIT %(limit)s
                 ) c
            ),
            picked AS (
                SELECT r.run_id, r.attempt_seq
                  FROM ardp.orc_run r
                  JOIN ranked k ON k.run_id = r.run_id AND k.attempt_seq = r.attempt_seq
                 ORDER BY k.priority DESC, k.rn, k.created_at
                 LIMIT %(limit)s
                   FOR UPDATE OF r SKIP LOCKED
            )
            UPDATE ardp.orc_run r
               SET requested_at = now(),
                   dispatch_engine_run_id = COALESCE(%(dispatch_engine_run_id)s,
                                                     r.dispatch_engine_run_id)
              FROM picked p
             WHERE r.run_id = p.run_id AND r.attempt_seq = p.attempt_seq
         RETURNING {_RUN_COLUMNS}
            """,
            {
                "status": RunStatus.REQUESTED.value,
                "module_id": module.module_id,
                "stale": stale_minutes,
                "limit": limit,
                "dispatch_engine_run_id": dispatch_engine_run_id,
            },
        ).fetchall()
        # 선점 질의의 스냅샷 뒤에 부모 재실행이 커밋됐을 수 있다. 다음 질의에서 다시 보고,
        # 완료된 새 부모 시도의 URI·계보로 갱신한다. 선점 표시가 커밋된 뒤에는 재실행이 거절된다.
        ready = []
        for row in rows:
            if self._refresh_claimed_inputs(row):
                ready.append(row)
            else:
                self.release(str(row["run_id"]), attempt_seq=row["attempt_seq"])
        rows = ready
        self._conn.commit()
        #: 이름은 조인 대신 선점한 단계에서 그대로 — 배치 전부가 같은 모듈이다.
        runs = [to_run(r) for r in rows]
        for run in runs:
            run.component_id = module.component_id
            run.component_nm = module.component_nm
            run.module_nm = module.module_nm
        return runs

    def _refresh_claimed_inputs(self, run: dict[str, Any]) -> bool:
        """미전송 자식이 부모의 재실행을 기다리고, 실제 읽을 최신 성공 시도로 계보를 바꾼다."""
        child = to_run(run)
        args = {"run_id": run["run_id"], "seq": run["attempt_seq"]}
        edges = [
            edge
            for edge in self.run_edges(child.run_id)
            if edge.child_run_id == child.run_id and edge.child_attempt_seq == child.attempt_seq
        ]
        parents = {
            parent.run_id: parent
            for parent in self.runs_by_ids(child.job_id, [e.parent_run_id for e in edges])
        }
        if any(
            (parent := parents.get(edge.parent_run_id)) is None
            or parent.status is not RunStatus.COMPLETED
            or not parent.output_uri
            for edge in edges
        ):
            return False
        for edge in edges:
            parent = parents[edge.parent_run_id]
            if edge.parent_attempt_seq == parent.attempt_seq:
                continue
            params = {**args, "parent": parent.run_id, "uri": parent.output_uri}
            self._conn.execute(
                "DELETE FROM ardp.orc_run_edge WHERE child_run_id = %(run_id)s"
                " AND child_attempt_seq = %(seq)s AND parent_run_id = %(parent)s",
                params,
            )
            self.link_inputs(child, [parent])
            if run["input_uri"] == edge.input_uri:
                run["input_uri"] = parent.output_uri
                self._conn.execute(
                    "UPDATE ardp.orc_run SET input_uri = %(uri)s"
                    " WHERE run_id = %(run_id)s AND attempt_seq = %(seq)s",
                    params,
                )
        return True

    def lock_job_runs(self, job_id: int) -> None:
        """재실행 검사 동안 기존 run의 선점·콜백을 막는다. 네트워크 I/O 전에 해제한다."""
        self._conn.execute(
            "SELECT run_id FROM ardp.orc_run WHERE job_id = %s"
            " ORDER BY run_id, attempt_seq FOR UPDATE",
            (job_id,),
        ).fetchall()

    # ── ③ 보냈다 · 되돌린다 ─────────────────────────────────────────

    def mark_running(self, run_id: str, *, attempt_seq: int | None = None) -> None:
        """202 수신. 이 «행»이 곧 그 시도다 — 세는 카운터가 따로 없다.

        `requested_at` 을 다시 찍는 이유 — 여기부터는 「보낸 시각」으로 읽히고
        (`RUNNING + 시각`), 타임아웃 스윕이 이 시각으로 콜백 유실을 잰다.

        `attempt_seq` 가 있으면 그 시도만 옮긴다 — 늦게 돌아온 202 가 그 사이 열린
        다음 시도를 «보냈다»로 만들지 못하게.
        """
        self._conn.execute(
            "UPDATE ardp.orc_run SET status = %(to)s, requested_at = now()"
            " WHERE run_id = %(run_id)s AND status = %(from)s"
            " AND (%(seq)s::integer IS NULL OR attempt_seq = %(seq)s)",
            {
                "to": RunStatus.RUNNING.value,
                "from": RunStatus.REQUESTED.value,
                "run_id": run_id,
                "seq": attempt_seq,
            },
        )

    def release(
        self, run_id: str, *, attempt_seq: int | None = None, delay_seconds: float | None = None
    ) -> None:
        """선점만 해제. 상태도 시도도 안 건드림.

        일시 신호(`Transient`)가 여기로 옴. 행이 `REQUESTED` 그대로라 되돌릴 것 없음.
        `delay_seconds` 가 있으면 그만큼 다시 집지 않는다 — 429 의 Retry-After (설계 0008 R2).
        """
        self._conn.execute(
            "UPDATE ardp.orc_run SET requested_at = NULL,"
            " not_before = CASE WHEN %(delay)s::float8 IS NULL THEN not_before"
            " ELSE now() + make_interval(secs => %(delay)s::float8) END"
            " WHERE run_id = %(run_id)s"
            " AND status = %(status)s AND (%(seq)s::integer IS NULL OR attempt_seq = %(seq)s)",
            {
                "run_id": run_id,
                "status": RunStatus.REQUESTED.value,
                "seq": attempt_seq,
                "delay": delay_seconds,
            },
        )

    def fail(
        self,
        run_id: str,
        *,
        status_msg: str,
        max_attempt: int,
        permanent: bool = False,
        attempt_seq: int | None = None,
        backoff_base_seconds: float = 0,
        backoff_max_seconds: float = 0,
    ) -> bool:
        """실패 1건 반영. **시도 행을 닫고, 한계 안이면 다음 시도 행을 INSERT.**

        - 반환값 = 「확정됐는가」(다음 시도가 없는가). `settle_job` 은 호출자가 결정
        - **여기 오는 건 «진짜 고장»뿐** — 4xx · 5xx · 실패 콜백 · 타임아웃.
          연결 거부와 429 는 `Transient` 라 `release()` 로 감
        - `permanent=True` 면 `attempt_seq` 와 무관하게 1회에 확정 (`OR-102`)
        - 사유가 시도마다 «자기 행»에 남는다 — 1차는 EOF, 3차는 타임아웃이
          각자 보인다. 카운터 모델이면 마지막 하나로 뭉개졌을 것
        - 새 시도 행이 곧 재제출 대기열이다. 늦은 신호(이미 닫힌 행)는 0행 — 안 덮는다
        - 한계는 행의 `retry_limit` 이 있으면 그것, 없으면 설정(`max_attempt`)이다 —
          백필이 살린 run 은 자기 예산으로 돈다
        - **입력 간선을 새 시도로 복사한다.** 재시도는 같은 부모의 같은 산출물을 다시 먹는다
        - 020 — 다음 시도는 `min(최대, 기본 × 2^(시도−1)) × 지터(0.5~1.5)` 뒤에 집힌다.
          `backoff_base_seconds` 가 0 이면 바로 집힌다 (지금까지와 같다)
        """
        row = self._conn.execute(
            """
            UPDATE ardp.orc_run
               SET status = %(failed)s, status_msg = %(msg)s, completed_at = now()
             WHERE run_id = %(run_id)s AND status = ANY(%(active)s)
               AND (%(seq)s::integer IS NULL OR attempt_seq = %(seq)s)
         RETURNING attempt_seq, job_id, module_id, run_type, input_uri, input_name,
                   job_connection_id, retry_limit, backfill_engine_run_id, doc_id
            """,
            {
                "failed": RunStatus.FAILED.value,
                "msg": status_msg[:4000],
                "active": [s.value for s in RUN_ACTIVE],
                "run_id": run_id,
                "seq": attempt_seq,
            },
        ).fetchone()
        if row is None:
            return False  # 이미 닫힘 — 늦은 신호는 결과를 덮지 않는다

        #: 백필이 준 예산이 있으면 그것이 이 run 의 한계다. 없으면 설정값.
        max_attempt = row["retry_limit"] or max_attempt
        if permanent or row["attempt_seq"] >= max_attempt:
            return True

        #: 부분 유니크(`run_one_open_attempt_idx`)가 「열린 시도 둘」을 막는다 —
        #: 두 워커가 동시에 재시도를 만들어도 하나만 통과 (ON CONFLICT DO NOTHING).
        self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, input_name, job_connection_id,
                                  retry_limit, backfill_engine_run_id, doc_id, not_before)
                 VALUES (%(run_id)s, %(seq)s, %(job_id)s, %(module_id)s,
                         %(run_type)s, %(requested)s, %(input_uri)s, %(input_name)s,
                         %(job_connection_id)s, %(retry_limit)s, %(backfill_engine_run_id)s,
                         %(doc_id)s,
                         CASE WHEN %(base)s::float8 > 0
                              THEN now() + make_interval(secs => least(
                                       %(max)s::float8,
                                       %(base)s::float8 * power(2, %(failed_seq)s - 1)
                                   ) * (0.5 + random()))
                         END)
            ON CONFLICT DO NOTHING
            """,
            {
                "run_id": run_id,
                "seq": row["attempt_seq"] + 1,
                "job_id": row["job_id"],
                "module_id": row["module_id"],
                "run_type": row["run_type"],
                "requested": RunStatus.REQUESTED.value,
                "input_uri": row["input_uri"],
                #: 이름도 접속 정보와 같은 이유로 옮긴다.
                "input_name": row["input_name"],
                #: **재시도 행이 접속 정보를 잃으면 안 된다.** 앞 시도의 값을
                #: 그대로 옮긴다 — 사본은 Job 이 사는 동안 바뀌지 않으므로 같은 값이다.
                "job_connection_id": row["job_connection_id"],
                #: 백필이 준 예산과 「누가 살렸나」도 그 예산이 다할 때까지 따라간다.
                "retry_limit": row["retry_limit"],
                "backfill_engine_run_id": row["backfill_engine_run_id"],
                #: 문서는 시도가 바뀌어도 같다. 간선 복사에는 판 간선도 섞여 있어 거기서 다시
                #: 계산하지 않는다 (017).
                "doc_id": row["doc_id"],
                "base": backoff_base_seconds,
                "max": backoff_max_seconds or backoff_base_seconds,
                "failed_seq": row["attempt_seq"],
            },
        )
        self.copy_input_edges(run_id, row["attempt_seq"], row["attempt_seq"] + 1)
        return False

    # ── ④ 끝났다 — 콜백이 부른다 ────────────────────────────────────

    def settle(
        self,
        run_id: str,
        *,
        completed: bool,
        output_uri: str | None = None,
        status_msg: str | None = None,
        component_version: str | None = None,
        max_attempt: int,
        attempt_seq: int | None = None,
        backoff_base_seconds: float = 0,
        backoff_max_seconds: float = 0,
    ) -> tuple[str, Run | None]:
        """콜백 1건 반영. **커밋은 호출자 담당** — 다음 단계 run 생성이 같은 트랜잭션.

        | 반환값 | 뜻 | 콜백에 줄 코드 |
        |---|---|---|
        | `"not_found"` | 모르는 run | 404 |
        | `"already"` | 이미 끝난 run | **200** — 4xx 면 컨테이너가 재시도 |
        | `"completed"` | 전진 | 200 |
        | `"failed"` | 실패 기록 (한계 안이면 새 시도 행) | 200 |

        `attempt_seq` 가 있으면 **그 시도가 열려 있을 때만** 반영한다. 시도 1 이
        타임아웃으로 접히고 시도 2 가 나간 뒤 시도 1 의 콜백이 늦게 오면, 그것은
        시도 2 의 결과가 아니다 — `"already"` 로 답하고 아무것도 안 옮긴다.
        """
        row = self._conn.execute(
            _RUN_VIEW + " WHERE r.run_id = %(run_id)s AND r.status = ANY(%(active)s)"
            " AND (%(seq)s::integer IS NULL OR r.attempt_seq = %(seq)s)"
            " FOR UPDATE OF r",
            {"run_id": run_id, "active": [s.value for s in RUN_ACTIVE], "seq": attempt_seq},
        ).fetchone()
        if row is None:
            #: 열린 시도가 없다 — 이미 끝났거나 아예 모르는 run.
            #: 이미 끝났으면 **조용히 200** (컨테이너 재시도가 정상이라서),
            #: 모르면 404. 둘을 가르는 것은 행의 존재뿐이다.
            known = self._conn.execute(
                "SELECT 1 FROM ardp.orc_run WHERE run_id = %s LIMIT 1", (run_id,)
            ).fetchone()
            if known is None:
                return "not_found", None
            latest = self.run(run_id)
            return "already", latest

        run = to_run(row)
        self.note_component_version(run.component_id, component_version)
        #: 카탈로그는 «지금» 버전 하나만 갖는다. 이 시도를 «실제로» 처리한 버전은
        #: 시도 행에 남긴다 — 과거 산출물이 어느 코드로 나왔는지의 답이 그것이다.
        if component_version:
            self._conn.execute(
                "UPDATE ardp.orc_run SET component_version = %s"
                " WHERE run_id = %s AND attempt_seq = %s",
                (component_version, run_id, run.attempt_seq),
            )
            run.component_version = component_version

        if completed:
            self._conn.execute(
                """
                UPDATE ardp.orc_run
                   SET status = %(status)s, output_uri = %(output)s,
                       status_msg = %(msg)s, completed_at = now()
                 WHERE run_id = %(run_id)s AND attempt_seq = %(seq)s
                """,
                {
                    "status": RunStatus.COMPLETED.value,
                    "output": output_uri,
                    "msg": status_msg,
                    "run_id": run_id,
                    "seq": run.attempt_seq,
                },
            )
            run.status = RunStatus.COMPLETED
            run.output_uri = output_uri
            run.status_msg = status_msg
            return "completed", run

        confirmed = self.fail(
            run_id,
            status_msg=status_msg or "컴포넌트가 실패를 알림 (사유 없음)",
            max_attempt=max_attempt,
            attempt_seq=run.attempt_seq,
            backoff_base_seconds=backoff_base_seconds,
            backoff_max_seconds=backoff_max_seconds,
        )
        run.status = RunStatus.FAILED if confirmed else RunStatus.REQUESTED
        return "failed", run

    def expired(
        self,
        *,
        timeout_minutes: int,
        limit: int,
        per_module: dict[int, int] | None = None,
    ) -> list[Run]:
        """만료된 run — 콜백 유실을 되돌리는 유일한 장치.

        - 폴링이 없으므로 이게 안 돌면 죽은 run 은 영원히 멈춤
        - **`RUNNING` 만 봄.** `REQUESTED` 는 선점 만료가 회수한다 (`claim` 조건)
        - `per_module` 은 모듈별 한계(분)다 (설계 0008 R4). 없는 모듈은 `timeout_minutes`
        """
        modules = per_module or {}
        rows = self._conn.execute(
            _RUN_VIEW
            + """
              LEFT JOIN unnest(%(module_ids)s::int[], %(minutes)s::int[]) AS t(module_id, minutes)
                     ON t.module_id = r.module_id
             WHERE r.status = %(running)s
               AND r.requested_at
                   < now() - make_interval(mins => COALESCE(t.minutes, %(timeout)s))
             ORDER BY r.requested_at
             LIMIT %(limit)s
            """,
            {
                "running": RunStatus.RUNNING.value,
                "timeout": timeout_minutes,
                "limit": limit,
                "module_ids": list(modules),
                "minutes": list(modules.values()),
            },
        ).fetchall()
        return [to_run(r) for r in rows]

    def open_count_in(self, module_ids: Sequence[int], *, zombie_minutes: int | None = None) -> int:
        """그 모듈들이 «함께» 처리 중인 작업 수 — 한도 키를 공유하는 모듈의 in-flight (0008 R1).

        `limit_for()` 는 컴포넌트 키(`dce` · `packager`)로 한도를 읽는다. 그 키를 쓰는 모듈이
        둘이면 둘의 `RUNNING` 을 합쳐 세야 한다 — 하나씩 세면 컨테이너에 한도의 두 배가 몰린다.

        021 — `zombie_minutes` 를 주면 취소로 접었지만 컴포넌트가 아직 처리 중일 수 있는 run
        (`aborted_at` 이 그 시간 안)도 센다. 취소할수록 컴포넌트에 더 보내지 않게.
        """
        if not module_ids:
            return 0
        row = self._conn.execute(
            """
            SELECT count(*) AS n FROM ardp.orc_run
             WHERE module_id = ANY(%(modules)s)
               AND (status = %(running)s
                    OR (%(zombie)s::integer IS NOT NULL AND status = %(aborted)s
                        AND aborted_at > now() - make_interval(mins => %(zombie)s)))
            """,
            {
                "modules": list(module_ids),
                "running": RunStatus.RUNNING.value,
                "aborted": RunStatus.ABORTED.value,
                "zombie": zombie_minutes,
            },
        ).fetchone()
        return int(row["n"])

    def unsent(
        self, module_id: int, *, timeout_minutes: int, stale_minutes: int, limit: int
    ) -> list[Run]:
        """집을 수 있는데 `timeout_minutes` 동안 못 나간 run — `expired()` 의 짝.

        - `expired()` 는 «보낸 뒤» 콜백이 안 온 것, 이것은 «보내지도 못한» 것
        - 조건은 `_CLAIMABLE` 그대로 — 보류는 고장이 아니므로 빠지고, 방금 집힌 행도 빠진다
        - 기다린 시간의 기점은 대기열에 들어온 때다. Job 생성 때 미리 등록된 1단계 run 은
          `created_at` 이 시작보다 이르므로 Job 이 `RUNNING` 이 된 때
          (`status_changed_at`)와 큰 쪽을 본다
        - 「닿지 않는다」는 판정은 호출자가 health 로 한다. 여기는 시간만 본다
        """
        rows = self._conn.execute(
            _RUN_VIEW
            + f"""
              JOIN ardp.orc_job j ON j.job_id = r.job_id
             WHERE r.module_id = %(module_id)s AND {_CLAIMABLE}
               AND GREATEST(r.created_at, j.status_changed_at)
                   < now() - make_interval(mins => %(timeout)s)
             ORDER BY r.created_at
             LIMIT %(limit)s
            """,
            {
                "module_id": module_id,
                "status": RunStatus.REQUESTED.value,
                "stale": stale_minutes,
                "timeout": timeout_minutes,
                "limit": limit,
            },
        ).fetchall()
        return [to_run(r) for r in rows]

    # ── ⑤ 조회 ──────────────────────────────────────────────────────

    def run(self, run_id: str) -> Run | None:
        """run 의 «지금» — 시도 중 가장 최신 행."""
        row = self._conn.execute(
            _LATEST + " WHERE r.run_id = %s ORDER BY r.run_id, r.attempt_seq DESC",
            (run_id,),
        ).fetchone()
        return to_run(row) if row else None

    def attempts(self, run_id: str) -> list[Run]:
        """시도 이력 — 행이 곧 계보다. 1차부터 차례로."""
        rows = self._conn.execute(
            _RUN_VIEW + " WHERE r.run_id = %s ORDER BY r.attempt_seq", (run_id,)
        ).fetchall()
        return [to_run(r) for r in rows]

    def open_count(self, module_id: int) -> int:
        """그 모듈이 지금 처리 중인 작업 수 — in-flight 예산의 분모.

        - 컴포넌트에 물어볼 필요 없음
        - 단, 그 컴포넌트가 우리 전용일 때만 맞는 계산. 안전망은 컴포넌트의 429
        """
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.orc_run WHERE module_id = %s AND status = %s",
            (module_id, RunStatus.RUNNING.value),
        ).fetchone()
        return int(row["n"])

    def pending(self, module_id: int, *, stale_minutes: int) -> bool:
        """그 모듈 대기열에 «지금 집을 수 있는» run 이 있나 — 센서용.

        선점된 지 얼마 안 된 행은 빼고 본다 — 안 빼면 방금 집힌 행 때문에
        센서가 빈 런을 띄운다.
        """
        row = self._conn.execute(
            f"""
            SELECT 1 FROM ardp.orc_run r
             WHERE r.module_id = %(module_id)s AND {_CLAIMABLE}
             LIMIT 1
            """,
            {
                "module_id": module_id,
                "status": RunStatus.REQUESTED.value,
                "stale": stale_minutes,
            },
        ).fetchone()
        return row is not None

    def lock_stage(self, job_id: int, module_id: int) -> None:
        """그 Job 의 그 단계 «배리어 판정»을 직렬화. 트랜잭션이 끝나면 자동 해제.

        ── 이 잠금이 필요한 이유 — 판정이 «남의 미커밋»에 걸린다 ────────
        형제 3건의 콜백이 각자 다른 연결로 동시에 들어오면, READ COMMITTED 에서는
        서로의 아직 «안 커밋된» `COMPLETED` 를 못 본다. 그래서 셋 다
        「아직 형제가 남았다」로 판정하고 **아무도 배리어를 안 연다.**
        실제 Postgres 로 재현됐다 (`OR-204`).

        행 잠금이 아니라 advisory 인 이유 — 형제 행들을 `FOR UPDATE` 로 잡으면
        각 콜백이 «자기 행»을 이미 쥔 채 남의 행을 기다려 교착이 난다.
        """
        self._conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"{job_id}:{module_id}",),
        )

    def open_in_stage(self, job_id: int, module_id: int) -> int:
        """그 Job 의 그 단계에서 «아직 안 끝난» run 수 — `n-file` 배리어 판정.

        **`lock_stage()` 를 먼저 부른 뒤에 세야 맞는 값이다** — 안 그러면 남의
        미커밋 전이를 못 보고 전원이 「아직 남았다」로 답한다.
        """
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.orc_run"
            " WHERE job_id = %s AND module_id = %s AND status = ANY(%s)",
            (job_id, module_id, [s.value for s in RUN_OPEN]),
        ).fetchone()
        return int(row["n"])

    def open_in_modules(self, job_id: int, module_ids: Sequence[int]) -> int:
        """그 Job 의 여러 단계에 걸친 «아직 안 끝난» run 수 — 배리어의 상류 판정.

        배리어 앞 단계만 세면 그보다 앞에서 보류·대기 중인 run 을 못 본다. 그 run 들은
        아직 이 단계에 자식조차 없으므로 «바로 앞 단계 0건»은 「다 끝났다」가 아니다.
        `lock_stage()` 뒤에 세야 맞는 값인 것은 `open_in_stage` 와 같다.
        """
        if not module_ids:
            return 0
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.orc_run"
            " WHERE job_id = %s AND module_id = ANY(%s) AND status = ANY(%s)",
            (job_id, list(module_ids), [s.value for s in RUN_OPEN]),
        ).fetchone()
        return int(row["n"])

    def completed_in_stage(self, job_id: int, module_id: int) -> int:
        """그 Job 의 그 단계에서 성공한 run 수. 0 이면 배리어를 열지 않고 Job 을 닫는다.

        `open_in_stage` 와 같이 `lock_stage()` 뒤에 세야 맞는 값이다.
        """
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.orc_run"
            " WHERE job_id = %s AND module_id = %s AND status = %s",
            (job_id, module_id, RunStatus.COMPLETED.value),
        ).fetchone()
        return int(row["n"])

    def stage_output(self, job_id: int, module_id: int) -> str | None:
        """그 Job 의 그 단계가 «실제로 쓴» 마지막 산출물.

        `delivered_uri` · `package_artifact_uri` 의 재료다.
        """
        row = self._conn.execute(
            "SELECT output_uri FROM ardp.orc_run"
            " WHERE job_id = %s AND module_id = %s AND status = %s"
            " ORDER BY completed_at DESC LIMIT 1",
            (job_id, module_id, RunStatus.COMPLETED.value),
        ).fetchone()
        return row["output_uri"] if row else None

    def runs_of_job(
        self,
        job_id: int,
        *,
        component_nm: str | None = None,
        status: str | None = None,
        limit: int = 500,
    ) -> list[Run]:
        """Job 의 run 목록 (`OR-IF-005`) — run 마다 «최신 시도» 한 줄."""
        narrow = ""
        if component_nm is not None:
            narrow += " AND t.component_nm = %(component_nm)s"
        if status is not None:
            narrow += " AND t.status = %(status)s"
        rows = self._conn.execute(
            f"""
            SELECT * FROM ({_LATEST}
             WHERE r.job_id = %(job_id)s
             ORDER BY r.run_id, r.attempt_seq DESC) t
             WHERE TRUE {narrow}
             ORDER BY t.created_at
             LIMIT %(limit)s
            """,
            {
                "job_id": job_id,
                "component_nm": component_nm,
                "status": status,
                "limit": limit,
            },
        ).fetchall()
        return [to_run(r) for r in rows]

    def stage_counts(self, job_id: int) -> dict[tuple[str, str], dict[str, int]]:
        """`(component_nm, module_nm)` → 상태별 run 수. 5단계 진행의 재료 (`OR-206`).

        **저장하지 않는다.** 진행은 표 × 이 집계로 «조회 때» 만듦.
        run 의 상태 = **최신 시도의 상태** — 닫힌 옛 시도를 세면 재시도 하나가
        run 두 개로 보인다.
        """
        rows = self._conn.execute(
            f"""
            SELECT component_nm, module_nm, status, count(*) AS n
              FROM ({_LATEST}
             WHERE r.job_id = %s
             ORDER BY r.run_id, r.attempt_seq DESC) t
             GROUP BY component_nm, module_nm, status
            """,
            (job_id,),
        ).fetchall()
        out: dict[tuple[str, str], dict[str, int]] = {}
        for r in rows:
            out.setdefault((r["component_nm"], r["module_nm"]), {})[r["status"]] = int(r["n"])
        return out

    def job_progress(self, job_ids: Sequence[int]) -> dict[int, JobProgress]:
        """Job 마다 화면 항목 다섯. 진행은 저장하지 않고 조회 시점에 만든다.

        계산 전부가 이 한 문장에 있다 — 최신 시도 추리기, 모수, 패키저 합치기,
        퍼센트, 단계 상태까지. 파이썬으로 나눠 담지 않는 이유는, 나누면 어디까지가
        SQL 이고 어디부터가 파이썬인지를 읽는 사람이 매번 되짚어야 하기 때문.

        규칙의 정본은 `docs/design/0002-job-list-and-detail-query.md` §5 다.

        눈여겨볼 CTE 는 여섯이다.

        - `latest`: run 의 상태는 최신 시도의 상태다. 같은 `run_id` 에 `attempt_seq`
          가 1·2·3 으로 쌓이므로, 안 거르면 run 하나가 세 건으로 세인다
        - `counted`: `CROSS JOIN stage_table` 로 run 이 없는 단계도 행으로 남긴다.
          안 그러면 미착수 항목이 사라져 화면이 다섯을 못 그린다
        - `alive`: `dead_before` 는 그 단계 앞에서 죽은 `1-file` 행의 누적합이다.
          `n-file` 의 실패는 행 하나이지 파일 하나가 아니라 안 뺀다
        - `sized`: `total` 은 항목이 최종적으로 가질 수이지 지금 있는 행 수가 아니다.
          그 단계의 행 수를 모수로 쓰면 run 이 하나씩 생길 때마다 모수가 늘어
          퍼센트가 내려간다. 상태 여섯의 합도 아니다
        - `cells`: 패키저는 봉인·발행 두 단계가 한 항목이라 상태 수도 모수도 더한다.
          봉인만 끝나면 `1 / 2` 로 절반이 찬다
        - `staged`: 단계 상태는 행에서 뽑은 임시값이다. 퍼센트를 쓰면 반올림과
          「끝난 행이 아직 없음」이 둘 다 `DRAFT` 로 떨어진다. `ardp.orc_job_stage`
          로 옮기기로 했고, 그때 이 절만 바뀐다

        Args:
            job_ids: 조회할 Job. 빈 목록이면 질의하지 않고 `{}` 를 돌려준다.

        Returns:
            `job_id` → `JobProgress`. 주지 않은 `job_id` 는 키에 없다.
        """
        if not job_ids:
            #: `ANY('{}')` 는 전체 스캔의 입구다. 부를 이유가 없으면 안 부른다.
            return {}

        rows = self._conn.execute(
            f"""
            WITH stage_table AS (
                SELECT * FROM unnest(
                    %(seqs)s::int[], %(components)s::text[], %(modules)s::text[],
                    %(run_types)s::text[], %(stage_ids)s::text[]
                ) AS t(seq, component_nm, module_nm, run_type, stage_id)
            ),
            latest AS (
                {_LATEST}
                 WHERE r.job_id = ANY(%(job_ids)s)
                 ORDER BY r.run_id, r.attempt_seq DESC
            ),
            counted AS (
                SELECT j.job_id, s.seq, s.stage_id, s.run_type,
                       count(l.status) AS rows,
                       count(*) FILTER (WHERE l.status = 'REGISTERED') AS registered,
                       count(*) FILTER (WHERE l.status = 'REQUESTED')  AS requested,
                       count(*) FILTER (WHERE l.status = 'STANDBY')    AS standby,
                       count(*) FILTER (WHERE l.status = 'RUNNING')    AS running,
                       count(*) FILTER (WHERE l.status = 'COMPLETED')  AS completed,
                       count(*) FILTER (WHERE l.status = 'FAILED')     AS failed,
                       count(*) FILTER (WHERE l.status = 'ABORTED')    AS aborted,
                       count(*) FILTER (
                           WHERE l.status IN ('COMPLETED', 'FAILED', 'ABORTED')
                       ) AS settled,
                       count(*) FILTER (WHERE l.status IN ('FAILED', 'ABORTED')) AS dead,
                       --  1단계 run 은 Job 등록 때 미리 생성되므로 첫 요청 시각을 쓴다.
                       --  2단계부터는 run 생성 시각이다. `requested_at` 은 선점·202 때 덮어쓴다.
                       CASE WHEN s.seq = (SELECT min(seq) FROM stage_table)
                            THEN min(l.requested_at)
                            ELSE min(l.created_at) END AS started_at,
                       max(l.completed_at) AS last_completed_at,
                       (SELECT min(h.held_at) FROM ardp.orc_job_hold h
                         WHERE h.job_id = j.job_id
                           AND (h.module_id IS NULL OR h.module_id = max(l.module_id))
                       ) AS held_at
                  FROM unnest(%(job_ids)s::bigint[]) AS j(job_id)
                 CROSS JOIN stage_table s
                  LEFT JOIN latest l ON l.job_id = j.job_id
                                    AND l.component_nm = s.component_nm
                                    AND l.module_nm    = s.module_nm
                 GROUP BY j.job_id, s.seq, s.stage_id, s.run_type
            ),
            alive AS (
                SELECT c.*,
                       first_value(c.rows) OVER (
                           PARTITION BY c.job_id ORDER BY c.seq
                       ) AS file_count,
                       coalesce(sum(
                           CASE WHEN c.run_type = '1-file' THEN c.dead ELSE 0 END
                       ) OVER (
                           PARTITION BY c.job_id ORDER BY c.seq
                           ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                       ), 0) AS dead_before
                  FROM counted c
            ),
            sized AS (
                SELECT a.*,
                       CASE WHEN a.stage_id IN ('package', 'relation') THEN 1
                            ELSE  a.file_count - a.dead_before END AS total
                  FROM alive a
            ),
            cells AS (
                SELECT job_id, stage_id,
                       min(seq)         AS seq,
                       sum(rows)        AS rows,
                       sum(registered)  AS registered,
                       sum(requested)   AS requested,
                       sum(standby)     AS standby,
                       sum(running)     AS running,
                       sum(completed)   AS completed,
                       sum(failed)      AS failed,
                       sum(aborted)     AS aborted,
                       sum(settled)     AS settled,
                       sum(total)       AS total,
                       max(file_count)  AS file_count,
                       --  단계 구분 없이 실패한 run 을 전부 센다. 각 항목
                       --  `counts.failed` 의 합과 맞아야 두 수를 대조할 수 있다.
                       sum(failed)      AS failed_here,
                       min(started_at)        AS started_at,
                       max(last_completed_at) AS last_completed_at,
                       min(held_at)           AS held_at
                  FROM sized
                 GROUP BY job_id, stage_id
            ),
            scored AS (
                SELECT c.*,
                       --  버림이라 「적어도 이만큼은 끝났다」이고, 100 은
                       --  `settled = total` 과 같은 뜻이 된다. 반올림이면
                       --  60455 건 중 60452 건에서 100 이 나와 세 건이 남았는데
                       --  다 됐다고 쓴다.
                       --
                       --  주석에 백분율 기호를 쓰지 않는다. 이 문자열은 psycopg 가
                       --  파라미터를 채우는 자리라 홑 기호가 플레이스홀더로 읽힌다.
                       CASE WHEN c.rows = 0 OR c.total = 0 THEN 0
                            ELSE least(100, floor(c.settled::numeric * 100 / c.total))::int
                       END AS percent
                  FROM cells c
            ),
            --  단계 상태는 임시로 «행»에서 뽑는다. 상태를 갖는 축이
            --  `orc_run.status` 하나뿐이라 단계에는 적을 자리가 없다.
            --  `ardp.orc_job_stage` 를 만들어 전이를 기록하기로 했고, 그때
            --  이 절이 그 표를 읽는 것으로 바뀐다.
            --
            --      FAILED    끝났는데 성공한 행이 하나도 없다
            --      DONE      끝난 행 = 모수 (한 건이라도 성공했다)
            --      RUNNING   보냈거나 끝난 행이 있다
            --      DRAFT     그 밖 — 행이 없거나 `REGISTERED` 뿐이다
            --
            --  **한 건 실패를 단계 실패로 세지 않는다.** 6만 건 중 한 건이 실패해도
            --  나머지는 계속 가고 다음 단계도 그것을 받는다. 그때 「실패」라고 쓰면
            --  도는 중인 단계가 멈춘 것으로 읽히고, 실패 «건수»는 `counts.failed` 가
            --  따로 답한다. 그래서 여기서는 「끝났는가」를 먼저 보고, 끝난 뒤에도
            --  성공이 0 일 때만 실패다.
            --
            --  `REGISTERED` 를 `RUNNING` 으로 안 세는 이유 — 그것은 대기열이 아니라
            --  등록만 된 상태이고, 그때 Job 은 아직 `DRAFT` 다 (`ddl/001`).
            --
            --  퍼센트에서 뽑지 않는 이유는 둘이다. 대상이 6만 건이면 반올림이
            --  302 건까지 퍼센트를 0 으로 내려 「작성 중」이 되고, 대기열에만
            --  올라간 단계는 끝난 행이 없어 퍼센트가 애초에 0 이다. 둘 다
            --  「아직 안 왔다」가 아니라 「왔는데 아직 안 끝났다」이다.
            --
            --  취소(`ABORTED`)는 실패로 안 센다 — `failed_files` 와 같은 판단이다.
            --
            --  `RUNNING` 으로 뽑혔는데 Job 이 `RUNNING` 이 아니면 Job 상태를 따른다.
            --
            --  019 — 보낼 것도 보낸 것도 없이 검수 대기(`STANDBY`)만 있으면 그 칸은 `STANDBY` 다.
            staged AS (
                SELECT s.*,
                       CASE WHEN s.total > 0 AND s.settled >= s.total
                              THEN CASE WHEN s.completed = 0 THEN 'FAILED' ELSE 'DONE' END
                            WHEN s.standby > 0 AND s.requested + s.running = 0
                              THEN 'STANDBY'
                            WHEN s.requested + s.running > 0 OR s.settled > 0
                              THEN j.status
                            ELSE 'DRAFT' END AS status
                  FROM scored s
                  JOIN ardp.orc_job j ON j.job_id = s.job_id
            ),
            current AS (
                SELECT DISTINCT ON (job_id) job_id, stage_id
                  FROM staged
                 WHERE rows > 0
                 ORDER BY job_id,
                          CASE WHEN running > 0 OR requested > 0 OR registered > 0
                                 OR standby > 0 THEN 1
                               WHEN failed > 0 THEN 2 ELSE 3 END,
                          CASE WHEN running > 0 OR requested > 0 OR registered > 0
                                 OR standby > 0 OR failed > 0 THEN seq ELSE -seq END
            )
            SELECT s.job_id, s.stage_id, s.seq, s.percent, s.status,
                   CASE WHEN s.rows = 0 THEN NULL ELSE s.total END AS total,
                   s.registered, s.requested, s.standby, s.running,
                   s.completed, s.failed, s.aborted,
                   s.file_count,
                   round(avg(s.percent) OVER (PARTITION BY s.job_id))::int AS job_percent,
                   coalesce(sum(s.failed_here) OVER (PARTITION BY s.job_id), 0)::int
                       AS failed_files,
                   cur.stage_id AS current_stage,
                   s.started_at,
                   --  처리 중이거나 요청 대기 중이면 조회 시각까지 계산한다.
                   --  보류로 요청이 멈췄으면 보류 시각에서 멈춘다.
                   --  검수 대기만 남았으면 마지막 완료 시각에서 멈춘다.
                   CASE WHEN s.started_at IS NULL THEN NULL
                        WHEN s.running > 0 THEN now()
                        WHEN s.requested > 0 AND s.held_at IS NULL THEN now()
                        WHEN s.requested > 0
                          THEN greatest(s.held_at, s.last_completed_at, s.started_at)
                        ELSE coalesce(s.last_completed_at, s.started_at) END AS finished_at
              FROM staged s
              LEFT JOIN current cur ON cur.job_id = s.job_id
             ORDER BY s.job_id, s.seq
            """,
            {"job_ids": list(job_ids), **as_arrays()},
        ).fetchall()

        out: dict[int, JobProgress] = {}
        cells: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            job_id = int(row["job_id"])
            cells.setdefault(job_id, []).append(
                {
                    "id": row["stage_id"],
                    "status": row["status"],
                    "percent": int(row["percent"]),
                    "counts": {
                        "total": None if row["total"] is None else int(row["total"]),
                        "registered": int(row["registered"]),
                        "requested": int(row["requested"]),
                        "standby": int(row["standby"]),
                        "running": int(row["running"]),
                        "completed": int(row["completed"]),
                        "failed": int(row["failed"]),
                        "aborted": int(row["aborted"]),
                    },
                    "started_at": row["started_at"],
                    "finished_at": row["finished_at"],
                    "elapsed_seconds": elapsed_seconds(row["started_at"], row["finished_at"]),
                }
            )
            out[job_id] = JobProgress(
                file_count=int(row["file_count"]),
                percent=int(row["job_percent"]),
                current_stage=row["current_stage"],
                failed_files=int(row["failed_files"]),
                stages=cells[job_id],
            )
        return out

    def connection_progress(self, job_id: int) -> list[dict[str, Any]]:
        """Job 의 «원천» 커넥션별 1단계 결과.

        run 이 하나도 없는 커넥션도 0 으로 나옵니다 — `LEFT JOIN` 인 이유입니다.
        빠지면 화면에서 그 커넥션이 통째로 사라지고, 사람은 등록이 안 된 줄 압니다.

        `secret` 은 «내보내지 않습니다». 평문이라 나가면 그대로 샙니다.
        `config` 는 해석하지 않고 그대로 냅니다 — 모양은 유형이 정하고 유형별
        분기는 커넥터의 `drivers/` 안에서 끝납니다 (`ddl/003`).
        """
        first = first_stage()
        rows = self._conn.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (r.run_id) r.run_id, r.job_connection_id, r.status
                  FROM ardp.orc_run r
                  JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                  JOIN ardp.orc_component c ON c.component_id = m.component_id
                 WHERE r.job_id = %(job_id)s
                   AND c.component_nm = %(component_nm)s
                   AND m.module_nm = %(module_nm)s
                 ORDER BY r.run_id, r.attempt_seq DESC
            )
            SELECT jc.job_connection_id, jc.connection_nm, jc.connection_type, jc.config,
                   count(l.run_id)                                    AS total,
                   count(*) FILTER (WHERE l.status = 'COMPLETED')     AS completed,
                   count(*) FILTER (WHERE l.status = 'FAILED')        AS failed,
                   count(*) FILTER (WHERE l.status = 'ABORTED')       AS aborted
              FROM ardp.orc_job_connection jc
              LEFT JOIN latest l ON l.job_connection_id = jc.job_connection_id
             WHERE jc.job_id = %(job_id)s AND jc.direction_type = 'source'
             GROUP BY jc.job_connection_id, jc.connection_nm, jc.connection_type, jc.config
             ORDER BY jc.job_connection_id
            """,
            {
                "job_id": job_id,
                "component_nm": first.component_nm,
                "module_nm": first.module_nm,
            },
        ).fetchall()
        return [
            {
                "job_connection_id": int(row["job_connection_id"]),
                "connection_nm": row["connection_nm"],
                "connection_type": row["connection_type"],
                "config": row["config"],
                "total": int(row["total"]),
                "completed": int(row["completed"]),
                "failed": int(row["failed"]),
                "aborted": int(row["aborted"]),
            }
            for row in rows
        ]

    def stage_outputs(
        self, job_id: int, stage_id: str, *, q: str, status: str = "", page: int, size: int
    ) -> tuple[list[dict[str, Any]], int]:
        """화면 칸 한 개의 산출물 한 쪽. 목록과 «거른 뒤»의 건수를 함께 냅니다.

        **기본은 전체 상태입니다** — `status` 로 좁히지 않으면 `orc_run.status` 를
        가리지 않습니다. 실패·중단 run 은 `output_uri` 가 없어 실을 것이 없지만, 그
        행 자체는 냅니다 — 산출물이 없다는 사실도 그 상태의 정보입니다.

        1행이 run 한 건의 «최신 시도»입니다. 시도 이력은 `GET /runs/{run_id}` 가
        냅니다. 한 칸이 모듈 둘이면(`package`) 둘 다 섞여 나옵니다.

        거르는 자리는 `DISTINCT ON` «뒤»(`hit` CTE)입니다. `latest` CTE 안에서 걸렀다면
        「그 run 의 주어진 상태인 시도 중 가장 늦은 것」이 되어, 시도 1 이 성공하고 시도 2 가
        지금 도는 run(재발행 직후)도 완료로 잘못 보입니다. «그 run 의 최신 시도가
        그 상태인가」를 봐야 맞습니다.

        `size_bytes` 는 여기서 안 읽습니다 — `status_msg` 는 `text` 이고 JSON 이라는
        보장이 없어 SQL 에서 캐스팅하면 평문 한 줄이 조회 전체를 깨뜨립니다.
        읽는 곳은 파이썬입니다 (`api.size_of`).

        Args:
            status: `orc_run.status` 값. 콤마로 여럿을 준다 (`COMPLETED,FAILED`).
                비어 있으면 전체 상태다. 모르는 값은 아무것도 안 맞춘다 — 조용히
                거르는 편이 오타로 500 을 내는 것보다 낫다.
        """
        stages = stages_of(stage_id)
        statuses = [value.strip() for value in status.split(",") if value.strip()]
        rows = self._conn.execute(
            """
            WITH latest AS (
                SELECT DISTINCT ON (r.run_id)
                       r.run_id, r.attempt_seq, r.input_uri, r.output_uri,
                       r.status, r.status_msg, r.completed_at, r.created_at
                  FROM ardp.orc_run r
                  JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                  JOIN ardp.orc_component c ON c.component_id = m.component_id
                 WHERE r.job_id = %(job_id)s
                   AND (c.component_nm, m.module_nm) IN (
                       SELECT * FROM unnest(%(components)s::text[], %(modules)s::text[])
                   )
                 ORDER BY r.run_id, r.attempt_seq DESC
            ),
            named AS (
                SELECT l.*, regexp_replace(l.input_uri, '^.*/', '') AS name FROM latest l
            ),
            hit AS (
                SELECT * FROM named
                 WHERE (cardinality(%(statuses)s::text[]) = 0
                        OR status = ANY(%(statuses)s::text[]))
                   AND (%(q)s = '' OR name ILIKE '%%' || %(q)s || '%%')
            )
            SELECT *, count(*) OVER () AS matched
              FROM hit
             ORDER BY completed_at DESC NULLS LAST, created_at DESC, run_id
             LIMIT %(size)s OFFSET %(offset)s
            """,
            {
                "job_id": job_id,
                "components": [s.component_nm for s in stages],
                "modules": [s.module_nm for s in stages],
                "q": q,
                "statuses": statuses,
                "size": size,
                "offset": (page - 1) * size,
            },
        ).fetchall()
        total = int(rows[0]["matched"]) if rows else 0
        return [
            {
                "run_id": str(row["run_id"]),
                "attempt_seq": int(row["attempt_seq"]),
                "name": row["name"],
                "input_uri": row["input_uri"],
                "output_uri": row["output_uri"],
                "status": row["status"],
                "status_msg": row["status_msg"],
                "completed_at": row["completed_at"],
            }
            for row in rows
        ], total

    def job_times(self, job_id: int) -> dict[str, datetime | None]:
        """Job 의 실행 시각과 종료 시각.

        실행 시각은 1단계 run 을 처음 보낸 시각이다. 종료 시각은 Job 이 닫힌 상태일 때만
        `status_changed_at` 이고, 재실행하면 Job 이 다시 열리므로 `None` 으로 돌아간다.
        """
        first = first_stage()
        row = self._conn.execute(
            """
            SELECT (SELECT min(r.requested_at)
                      FROM ardp.orc_run r
                      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                      JOIN ardp.orc_component c ON c.component_id = m.component_id
                     WHERE r.job_id = j.job_id
                       AND c.component_nm = %(component_nm)s
                       AND m.module_nm = %(module_nm)s) AS started_at,
                   CASE WHEN j.status = ANY(%(closed)s) THEN j.status_changed_at END AS finished_at
              FROM ardp.orc_job j
             WHERE j.job_id = %(job_id)s
            """,
            {
                "job_id": job_id,
                "component_nm": first.component_nm,
                "module_nm": first.module_nm,
                "closed": [JobStatus.DONE.value, JobStatus.FAILED.value, JobStatus.CANCELED.value],
            },
        ).fetchone()
        if row is None:
            return {"started_at": None, "finished_at": None}
        return {"started_at": row["started_at"], "finished_at": row["finished_at"]}

    def job_outputs(
        self, job_id: int, *, q: str, page: int, size: int
    ) -> tuple[list[dict[str, Any]], int]:
        """수집 run 한 쪽과 각 run 에서 간선으로 도달한 run 의 최신 시도. 검색 뒤 건수를 함께 반환.

        페이지를 먼저 자른 뒤 그 수집 run 만 간선을 따라 내려가므로 비용이 Job 크기와
        무관하다. 반환 행은 (수집 run, 도달한 run) 쌍이고 수집 run 자신도 포함한다.
        """
        first = first_stage()
        params = {
            "job_id": job_id,
            "root_component": first.component_nm,
            "root_module": first.module_nm,
            "q": q,
            "size": size,
            "offset": (page - 1) * size,
            **as_arrays(),
        }
        hit = """
            root AS (
                SELECT DISTINCT ON (r.run_id)
                       r.run_id, r.job_connection_id,
                       coalesce(r.input_name, regexp_replace(r.input_uri, '^.*/', '')) AS name
                  FROM ardp.orc_run r
                  JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                  JOIN ardp.orc_component c ON c.component_id = m.component_id
                 WHERE r.job_id = %(job_id)s
                   AND c.component_nm = %(root_component)s
                   AND m.module_nm = %(root_module)s
                 ORDER BY r.run_id, r.attempt_seq DESC
            ),
            hit AS (
                SELECT * FROM root
                 WHERE %(q)s = '' OR name ILIKE '%%' || %(q)s || '%%'
            )
        """
        total = self._conn.execute(f"WITH {hit} SELECT count(*) AS n FROM hit", params).fetchone()[
            "n"
        ]
        rows = self._conn.execute(
            f"""
            WITH RECURSIVE {hit},
            page AS (
                SELECT * FROM hit ORDER BY run_id LIMIT %(size)s OFFSET %(offset)s
            ),
            reach AS (
                SELECT run_id AS root_id, run_id FROM page
                UNION
                SELECT x.root_id, e.child_run_id
                  FROM reach x
                  JOIN ardp.orc_run_edge e ON e.parent_run_id = x.run_id
            ),
            stage_table AS (
                SELECT * FROM unnest(
                    %(seqs)s::int[], %(components)s::text[], %(modules)s::text[],
                    %(stage_ids)s::text[]
                ) AS t(seq, component_nm, module_nm, stage_id)
            )
            SELECT p.run_id AS root_id, p.name, jc.connection_nm,
                   l.run_id, l.status, l.requested_at, l.completed_at,
                   s.stage_id, s.seq, now() AS as_of
              FROM page p
              JOIN reach x ON x.root_id = p.run_id
              CROSS JOIN LATERAL (
                  SELECT r.run_id, r.status, r.requested_at, r.completed_at, r.module_id
                    FROM ardp.orc_run r
                   WHERE r.run_id = x.run_id
                   ORDER BY r.attempt_seq DESC
                   LIMIT 1
              ) l
              JOIN ardp.orc_component_module m ON m.module_id = l.module_id
              JOIN ardp.orc_component c ON c.component_id = m.component_id
              JOIN stage_table s ON s.component_nm = c.component_nm AND s.module_nm = m.module_nm
              LEFT JOIN ardp.orc_job_connection jc ON jc.job_connection_id = p.job_connection_id
             ORDER BY p.run_id, s.seq
            """,
            params,
        ).fetchall()
        return [
            {
                "root_id": str(row["root_id"]),
                "name": row["name"],
                "connection_nm": row["connection_nm"],
                "run_id": str(row["run_id"]),
                "status": row["status"],
                "requested_at": row["requested_at"],
                "completed_at": row["completed_at"],
                "stage_id": row["stage_id"],
                "seq": int(row["seq"]),
                "as_of": row["as_of"],
            }
            for row in rows
        ], int(total)

    def failed_runs_of_job(
        self,
        job_id: int,
        *,
        stages: Sequence[str],
        file_name: str,
        page: int,
        size: int,
        run_id: str = "",
    ) -> tuple[list[dict[str, Any]], int]:
        """최신 시도가 `FAILED` 인 run 한 쪽과 «거른 뒤»의 건수.

        파일명은 실패 run 에서 간선을 child → parent 로 거슬러 만난 수집 run 의
        이름이다. 수집 run 이 여럿이면(n-file 단계) 하나를 고를 수 없어 `''` 이다.

        `job_outputs` 와 달리 페이지를 먼저 자르지 못한다 — 파일명 필터가 간선을
        올라간 «뒤»에야 걸린다. 비용은 Job 크기가 아니라 실패 run 수에 비례한다.

        `status_msg` 는 원문 그대로 낸다. `text` 이고 JSON 이라는 보장이 없어 SQL 에서
        캐스팅하면 평문 한 줄이 조회 전체를 깨뜨린다 (`stage_outputs` 와 같은 이유).

        Args:
            stages: 화면 칸 이름. 비어 있으면 전체 단계다.
            run_id: Run ID 정확 일치. 비어 있으면 전체 run 이다.
            file_name: 파일명 부분 일치. `%` · `_` 는 글자 그대로 찾는다.
        """
        first = first_stage()
        rows = self._conn.execute(
            r"""
            WITH RECURSIVE
            stage_table AS (
                SELECT * FROM unnest(
                    %(seqs)s::int[], %(components)s::text[], %(modules)s::text[],
                    %(stage_ids)s::text[]
                ) AS t(seq, component_nm, module_nm, stage_id)
            ),
            failed AS (
                SELECT *
                  FROM (
                      SELECT DISTINCT ON (r.run_id)
                             r.run_id, r.attempt_seq, r.status, r.status_msg, r.completed_at,
                             s.stage_id
                        FROM ardp.orc_run r
                        JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                        JOIN ardp.orc_component c ON c.component_id = m.component_id
                        JOIN stage_table s ON s.component_nm = c.component_nm
                                          AND s.module_nm = m.module_nm
                       WHERE r.job_id = %(job_id)s
                         AND (%(run_id)s = '' OR r.run_id::text = %(run_id)s)
                       ORDER BY r.run_id, r.attempt_seq DESC
                  ) t
                 WHERE t.status = 'FAILED'
                   AND (cardinality(%(stages)s::text[]) = 0 OR t.stage_id = ANY(%(stages)s))
            ),
            up AS (
                SELECT run_id AS failed_id, run_id FROM failed
                UNION
                SELECT u.failed_id, e.parent_run_id
                  FROM up u
                  JOIN ardp.orc_run_edge e ON e.child_run_id = u.run_id
            ),
            source AS (
                SELECT DISTINCT ON (u.failed_id, r.run_id)
                       u.failed_id,
                       coalesce(r.input_name, regexp_replace(r.input_uri, '^.*/', '')) AS name
                  FROM up u
                  JOIN ardp.orc_run r ON r.run_id = u.run_id
                  JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                  JOIN ardp.orc_component c ON c.component_id = m.component_id
                 WHERE c.component_nm = %(root_component)s
                   AND m.module_nm = %(root_module)s
                 ORDER BY u.failed_id, r.run_id, r.attempt_seq DESC
            ),
            named AS (
                SELECT f.*,
                       coalesce(
                           (SELECT CASE WHEN count(*) = 1 THEN min(s.name) END
                              FROM source s
                             WHERE s.failed_id = f.run_id),
                           ''
                       ) AS file_name
                  FROM failed f
            ),
            hit AS (
                SELECT * FROM named
                 WHERE %(file_name)s = ''
                    OR file_name ILIKE '%%' || %(file_name)s || '%%' ESCAPE '\'
            )
            SELECT run_id, stage_id, attempt_seq, file_name, status_msg, completed_at,
                   count(*) OVER () AS matched
              FROM hit
             ORDER BY completed_at, run_id
             LIMIT %(size)s OFFSET %(offset)s
            """,
            {
                "job_id": job_id,
                "run_id": run_id,
                "stages": list(stages),
                "file_name": (
                    file_name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                ),
                "root_component": first.component_nm,
                "root_module": first.module_nm,
                "size": size,
                "offset": (page - 1) * size,
                **as_arrays(),
            },
        ).fetchall()
        total = int(rows[0]["matched"]) if rows else 0
        return [
            {
                "run_id": str(row["run_id"]),
                "stage_id": row["stage_id"],
                "attempt_seq": int(row["attempt_seq"]),
                "file_name": row["file_name"],
                "status_msg": row["status_msg"],
                "completed_at": row["completed_at"],
            }
            for row in rows
        ], total

    def list_jobs(
        self,
        *,
        q: str | None = None,
        state: str | None = None,
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[Job], int]:
        """목록 한 쪽과 필터를 적용한 전체 건수.

        페이지를 서버가 자르는 이유 — 화면이 전부 받아 자르면 Job 수에 비례해
        첫 렌더링이 늦어지고, 그 코드는 목록이 커지는 날 다시 써야 한다.

        `ORDER BY` 에 `job_id` 를 덧붙이는 이유 — `created_at` 이 같은 Job 이
        둘이면 페이지 경계에서 순서가 흔들려 한 건이 두 번 나오거나 빠진다.

        Args:
            q: 제목 부분 일치. 대소문자를 안 가린다.
            state: `orc_job.status` 값. 콤마로 여럿을 준다 (`DRAFT,RUNNING`).
                모르는 값은 아무것도 안 맞춘다 — 조용히 거르는 편이 오타로
                500 을 내는 것보다 낫다.
            page: 1부터.
            size: 한 쪽의 건수.
        """
        states = [value.strip() for value in state.split(",") if value.strip()] if state else []

        narrow = ""
        if q:
            narrow += " AND title ILIKE %(like)s"
        if states:
            narrow += " AND status = ANY(%(states)s)"

        args = {
            "like": f"%{q}%" if q else None,
            "states": states,
            "limit": max(1, size),
            "offset": max(0, (max(1, page) - 1) * max(1, size)),
        }
        total = int(
            self._conn.execute(
                f"SELECT count(*) AS n FROM ardp.orc_job WHERE TRUE {narrow}", args
            ).fetchone()["n"]
        )
        rows = self._conn.execute(
            f"""
            SELECT job_id, title, status, status_msg, parameters, created_at, priority
              FROM ardp.orc_job
             WHERE TRUE {narrow}
             ORDER BY created_at DESC, job_id DESC
             LIMIT %(limit)s OFFSET %(offset)s
            """,
            args,
        ).fetchall()
        return [to_job(row) for row in rows], total

    def count_jobs_by_status(self) -> dict[str, int]:
        """상태별 Job 수. 필터와 무관한 전체 집계다.

        화면 상단 칩에 붙는 건수이고, 필터를 걸어도 안 변해야 사람이 다른
        상태로 옮겨 갈 수 있다.
        """
        rows = self._conn.execute(
            "SELECT status, count(*) AS n FROM ardp.orc_job GROUP BY status"
        ).fetchall()
        return {row["status"]: int(row["n"]) for row in rows}

    def job_activity(self, job_ids: Sequence[int]) -> dict[int, datetime]:
        """Job 마다 run 이 가장 최근에 움직인 시각. 진행률의 기준 시각이다.

        여기만 최신 시도로 안 거른다. 옛 시도의 시각은 어차피 더 이르므로
        거르나 안 거르나 `max` 가 같고, 안 거르는 쪽이 문장이 짧다.

        세 시각을 접는 이유 — 끝난 run 은 `completed_at`, 보낸 run 은
        `requested_at`, 등록만 된 run 은 `created_at` 밖에 없다. 하나만 보면
        아직 아무것도 안 끝난 Job 의 시각이 통째로 빈다.
        """
        if not job_ids:
            return {}
        rows = self._conn.execute(
            """
            SELECT job_id,
                   max(coalesce(completed_at, requested_at, created_at)) AS at
              FROM ardp.orc_run
             WHERE job_id = ANY(%(job_ids)s)
             GROUP BY job_id
            """,
            {"job_ids": list(job_ids)},
        ).fetchall()
        return {int(row["job_id"]): row["at"] for row in rows if row["at"] is not None}

    def queue_depth(self) -> list[tuple[str, str, str, int]]:
        """`(component_nm, module_nm, status, 건수)` — `__main__ status` 의 재료.

        관측 대상은 「살아 있는 run 의 수」. 그 수가 안 줄면 그게 유일한 신호.
        """
        rows = self._conn.execute(
            f"""
            SELECT component_nm, module_nm, status, count(*) AS n
              FROM ({_LATEST} ORDER BY r.run_id, r.attempt_seq DESC) t
             GROUP BY component_nm, module_nm, status
             ORDER BY component_nm, module_nm, status
            """
        ).fetchall()
        return [(r["component_nm"], r["module_nm"], r["status"], int(r["n"])) for r in rows]

    def module_stats(self) -> dict[tuple[str, str], dict[str, Any]]:
        """모듈별 집계 — 컴포넌트 KPI 의 재료 (`stages/kpi.py`). 열쇠는 `(component_nm, module_nm)`.

        - run 의 «최신 시도» 로 센다. 재시도 끝에 성공한 run 은 성공 1건이다
        - 내용 수치는 성공 콜백의 `status_msg`(계보 정보)에서 꺼낸다. 그 모양은 컴포넌트의
          것이라 JSON 이 아니거나 그 칸이 없을 수 있다 — 그러면 그 run 은 합에서 빠지고,
          실은 run 이 한 건도 없으면 합은 `None` 이다 (0 이 아니다)
        - `avg_seconds` 는 보낸 시각부터 콜백까지다
        """
        rows = self._conn.execute(
            f"""
            WITH latest AS (
                SELECT DISTINCT ON (r.run_id)
                       r.module_id, r.status, r.requested_at, r.completed_at,
                       CASE WHEN r.status = %(completed)s AND r.status_msg IS JSON OBJECT
                            THEN r.status_msg::jsonb END AS info
                  FROM ardp.orc_run r
                 ORDER BY r.run_id, r.attempt_seq DESC
            )
            SELECT c.component_nm, m.module_nm,
                   count(*) FILTER (WHERE l.status = %(completed)s) AS completed,
                   count(*) FILTER (WHERE l.status = %(failed)s) AS failed,
                   count(*) FILTER (WHERE l.status = %(running)s) AS running,
                   count(*) FILTER (WHERE l.status = %(requested)s) AS waiting,
                   avg(extract(epoch FROM l.completed_at - l.requested_at))
                       FILTER (WHERE l.status = %(completed)s
                                 AND l.completed_at >= l.requested_at) AS avg_seconds,
                   sum({_info_number("size_bytes")}) AS size_bytes,
                   sum({_info_number("document_management", "lineage", "file_count")})
                       AS file_count,
                   sum({_info_number("document_management", "lineage", "total_size")})
                       AS total_size,
                   sum({_info_number("pairs", "total")}) AS pairs_total,
                   sum({_info_number("pairs", "judged")}) AS pairs_judged,
                   sum({_info_items("term")}) AS terms,
                   sum({_info_items("entity")}) AS entities,
                   sum({_info_items("field")}) AS fields,
                   sum({_info_items("claim")}) AS claims
              FROM latest l
              JOIN ardp.orc_component_module m ON m.module_id = l.module_id
              JOIN ardp.orc_component c ON c.component_id = m.component_id
             GROUP BY c.component_nm, m.module_nm
            """,
            {
                "completed": RunStatus.COMPLETED.value,
                "failed": RunStatus.FAILED.value,
                "running": RunStatus.RUNNING.value,
                "requested": RunStatus.REQUESTED.value,
            },
        ).fetchall()
        return {
            (row["component_nm"], row["module_nm"]): {
                key: (float(value) if isinstance(value, Decimal) else value)
                for key, value in row.items()
                if key not in ("component_nm", "module_nm")
            }
            for row in rows
        }

    def last_completed_info(self, module_id: int) -> dict[str, Any] | None:
        """그 모듈에서 가장 최근에 성공한 run 의 계보 정보(`status_msg`). 없으면 `None`."""
        row = self._conn.execute(
            """
            SELECT r.status_msg::jsonb AS info FROM ardp.orc_run r
             WHERE r.module_id = %s AND r.status = %s AND r.status_msg IS JSON OBJECT
             ORDER BY r.completed_at DESC NULLS LAST
             LIMIT 1
            """,
            (module_id, RunStatus.COMPLETED.value),
        ).fetchone()
        return row["info"] if row else None

    def timing_jobs(self, *, date_from: date, date_to: date) -> list[dict[str, Any]]:
        """기간 안에 최초 Stage가 시작한 Job. 한국 시간 기준 [date_from, date_to).

        시작 시각 내림차순. 미시작 및 실행 중인 Job은 제외.
        """
        first = first_stage()
        return self._conn.execute(
            """
            SELECT j.job_id, j.title, j.status, j.parameters,
                   started.at AS started_at, j.status_changed_at AS completed_at
              FROM ardp.orc_job j
              JOIN LATERAL (
                  SELECT min(r.requested_at) AS at
                    FROM ardp.orc_run r
                    JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                    JOIN ardp.orc_component c ON c.component_id = m.component_id
                   WHERE r.job_id = j.job_id AND c.component_nm = %(component)s
                     AND m.module_nm = %(module)s
              ) started ON true
             WHERE j.status IN ('DONE', 'FAILED', 'STANDBY', 'CANCELED')
               AND started.at >= (%(date_from)s::date::timestamp AT TIME ZONE 'Asia/Seoul')
               AND started.at < (%(date_to)s::date::timestamp AT TIME ZONE 'Asia/Seoul')
             ORDER BY started.at DESC, j.job_id DESC
            """,
            {
                "date_from": date_from,
                "date_to": date_to,
                "component": first.component_nm,
                "module": first.module_nm,
            },
        ).fetchall()

    def timing_jobs_by_id(self, job_ids: Sequence[int]) -> list[dict[str, Any]]:
        """처리 시간 분석에 표시할 Job 정보. 없는 `job_id` 는 결과에서 빠짐. `job_id` 순서.

        `review_stages` · `standby_stages` 는 검수 대기가 섞였을 수 있는 칸의 판정 재료.
        """
        return self._conn.execute(
            "SELECT job_id, title, status, parameters, review_stages, standby_stages"
            " FROM ardp.orc_job WHERE job_id = ANY(%s::bigint[]) ORDER BY job_id",
            (list(job_ids),),
        ).fetchall()

    def timing_documents(
        self, job_ids: Sequence[int], *, query: str | None, limit: int
    ) -> list[dict[str, Any]]:
        """작업들이 처리한 문서. 문서는 수집 run(최신 시도) 하나.

        `started_at` · `ended_at` 은 그 문서 run 들의 첫 전송 · 마지막 끝, `failed_attempts` 는
        실패 · 취소 시도 수. `query` 는 문서 이름의 부분 일치(대소문자 무시).
        """
        if not job_ids:
            return []
        first = first_stage()
        return self._conn.execute(
            """
            SELECT j.job_id, j.title, j.status, j.parameters,
                   d.run_id::text AS doc_id,
                   coalesce(d.input_name, regexp_replace(d.input_uri, '^.*/', '')) AS doc_name,
                   d.status_msg AS doc_msg, span.started_at, span.ended_at, span.failed_attempts
              FROM ardp.orc_job j
              JOIN ardp.orc_component c ON c.component_nm = %(component)s
              JOIN ardp.orc_component_module m
                ON m.component_id = c.component_id AND m.module_nm = %(module)s
              JOIN LATERAL (
                   SELECT DISTINCT ON (r.run_id) r.run_id, r.input_name, r.input_uri, r.status_msg
                     FROM ardp.orc_run r
                    WHERE r.job_id = j.job_id AND r.module_id = m.module_id
                    ORDER BY r.run_id, r.attempt_seq DESC
              ) d ON true
              LEFT JOIN LATERAL (
                   SELECT min(r.requested_at) AS started_at, max(r.completed_at) AS ended_at,
                          count(*) FILTER (WHERE r.status IN ('FAILED', 'ABORTED'))
                              AS failed_attempts
                     FROM ardp.orc_run r
                    WHERE r.job_id = j.job_id AND r.doc_id = d.run_id
              ) span ON true
             WHERE j.job_id = ANY(%(job_ids)s::bigint[])
               AND (%(query)s::text IS NULL
                    OR coalesce(d.input_name, d.input_uri) ILIKE '%%' || %(query)s || '%%')
             ORDER BY doc_name, j.job_id DESC
             LIMIT %(limit)s
            """,
            {
                "component": first.component_nm,
                "module": first.module_nm,
                "job_ids": list(job_ids),
                "query": query or None,
                "limit": limit,
            },
        ).fetchall()

    def timeline_runs(self, job_id: int, *, doc_id: str | None = None) -> list[dict[str, Any]]:
        """Job 의 run 시도 전부(재시도 포함)와 계보 step 시각의 처음 · 끝.

        - `doc_id` 를 주면 그 문서의 run 과 문서 없는 Job 단위 run(판 스냅샷 · 제안 가져오기 ·
          관계 분석 · 패키지)만
        - `first_step_at` · `last_step_at` 은 성공 시도 계보의 모든 `started_at` · `ended_at` 중
          처음 · 끝. 실패 시도는 계보가 없어 `NULL`
        - `reason` 은 성공이 아닌 시도의 사유(`status_msg` 앞 500자)
        - `doc_name` · `doc_msg` 는 문서의 뿌리 run(수집) 것. `timing_attempts` 와 같은 이유
        - `chunk_count` 는 의미 분석 성공 시도의 Chunk 수
        """
        stamp = (
            "CASE WHEN {v} ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}[T ]\\d{{2}}:\\d{{2}}'"
            " THEN ({v})::timestamptz END"
        )
        return self._conn.execute(
            f"""
            SELECT r.run_id::text AS run_id, r.attempt_seq, r.doc_id::text AS doc_id, r.module_id,
                   c.component_nm, m.module_nm, r.status, r.created_at, r.requested_at,
                   r.completed_at, r.component_version,
                   coalesce(doc.name, r.input_name) AS doc_name, doc.status_msg AS doc_msg,
                   CASE WHEN NOT lineage.ok THEN left(r.status_msg, 500) END AS reason,
                   steps.first_step_at, steps.last_step_at,
                   CASE WHEN lineage.ok THEN jsonb_array_length(jsonb_path_query_first(
                       lineage.info, 'strict $.steps[*] ? (@.name == "chunks").chunks',
                       '{{}}'::jsonb, true)) END AS chunk_count
              FROM ardp.orc_run r
              JOIN ardp.orc_component_module m ON m.module_id = r.module_id
              JOIN ardp.orc_component c ON c.component_id = m.component_id
             CROSS JOIN LATERAL (
                   SELECT r.status = 'COMPLETED' AND r.status_msg IS JSON OBJECT AS ok,
                          CASE WHEN r.status = 'COMPLETED' AND r.status_msg IS JSON OBJECT
                               THEN r.status_msg::jsonb END AS info
             ) lineage
              LEFT JOIN LATERAL (
                   SELECT min({stamp.format(v="s #>> '{}'")}) AS first_step_at,
                          (SELECT max({stamp.format(v="e #>> '{}'")})
                             FROM jsonb_path_query(lineage.info, 'lax $.**.ended_at') e
                          ) AS last_step_at
                     FROM jsonb_path_query(lineage.info, 'lax $.**.started_at') s
              ) steps ON lineage.ok
              LEFT JOIN LATERAL (
                   SELECT coalesce(d.input_name, regexp_replace(d.input_uri, '^.*/', '')) AS name,
                          d.status_msg
                     FROM ardp.orc_run d
                    WHERE d.run_id = r.doc_id
                    ORDER BY d.attempt_seq DESC
                    LIMIT 1
              ) doc ON true
             WHERE r.job_id = %(job_id)s
               AND (%(doc_id)s::uuid IS NULL OR r.doc_id IS NULL OR r.doc_id = %(doc_id)s::uuid)
             ORDER BY r.doc_id NULLS LAST, r.created_at, r.run_id, r.attempt_seq
            """,
            {"job_id": job_id, "doc_id": doc_id},
        ).fetchall()

    def overlapping_runs(
        self, windows: Sequence[tuple[int, datetime, datetime]]
    ) -> list[dict[str, Any]]:
        """창마다 같은 모듈에서 그 시간대에 보내져 있던 시도. 모든 Job 을 봄.

        창은 `(module_id, 시작, 끝)` 이고 결과의 `window` 가 그 순번. 보낸 적 없는 시도
        (`requested_at` 이 선점 시각인 `REQUESTED`)는 제외. 계보 step 의 처음 · 끝도 함께 —
        같은 컴포넌트가 그 run 을 실제로 처리한 구간이라 직렬 처리 여부의 판단 재료.
        """
        if not windows:
            return []
        stamp = (
            "CASE WHEN {v} ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}[T ]\\d{{2}}:\\d{{2}}'"
            " THEN ({v})::timestamptz END"
        )
        return self._conn.execute(
            f"""
            WITH w AS (
                SELECT * FROM unnest(%(modules)s::bigint[], %(froms)s::timestamptz[],
                                     %(tos)s::timestamptz[])
                       WITH ORDINALITY AS w(module_id, from_at, to_at, window_no)
            )
            SELECT w.window_no - 1 AS window, r.job_id, r.run_id::text AS run_id, r.attempt_seq,
                   r.status, r.requested_at, r.completed_at,
                   coalesce(doc.name, r.input_name) AS doc_name,
                   steps.first_step_at, steps.last_step_at
              FROM w
              JOIN ardp.orc_run r
                ON r.module_id = w.module_id AND r.requested_at IS NOT NULL
               AND r.status <> 'REQUESTED'
               AND r.requested_at < w.to_at AND coalesce(r.completed_at, now()) > w.from_at
             CROSS JOIN LATERAL (
                   SELECT CASE WHEN r.status = 'COMPLETED' AND r.status_msg IS JSON OBJECT
                               THEN r.status_msg::jsonb END AS info
             ) lineage
              LEFT JOIN LATERAL (
                   SELECT min({stamp.format(v="s #>> '{}'")}) AS first_step_at,
                          (SELECT max({stamp.format(v="e #>> '{}'")})
                             FROM jsonb_path_query(lineage.info, 'lax $.**.ended_at') e
                          ) AS last_step_at
                     FROM jsonb_path_query(lineage.info, 'lax $.**.started_at') s
              ) steps ON true
              LEFT JOIN LATERAL (
                   SELECT coalesce(d.input_name, regexp_replace(d.input_uri, '^.*/', '')) AS name
                     FROM ardp.orc_run d
                    WHERE d.run_id = r.doc_id
                    ORDER BY d.attempt_seq DESC
                    LIMIT 1
              ) doc ON true
             ORDER BY w.window_no, r.requested_at
            """,
            {
                "modules": [module for module, _, _ in windows],
                "froms": [start for _, start, _ in windows],
                "tos": [end for _, _, end in windows],
            },
        ).fetchall()

    def timing_attempts(
        self, job_ids: Sequence[int], *, include_points: bool = True
    ) -> list[dict[str, Any]]:
        """Job의 run별 최신 시도와 전체 시도 수. 과거 계보는 읽지 않는다.

        Stage 전용 조회는 계보 대신 청크 수만 반환하고 원본 문서 조인을 생략한다.

        `info`(계보 JSON)는 step 기록을 남기는 칸(`timing.STEP_STAGES`)의 성공 시도만 읽음.
        나머지 칸의 `status_msg` 는 시각 계산에 불필요하고 크기 때문.

        `input_name` 은 문서의 뿌리 run(`run_id = doc_id`)의 원본 파일명. 뒤 단계 run 의 입력은
        앞 단계 산출물(`document.json` 등)이라 자기 이름으로는 원본 문서를 알 수 없기 때문.
        뿌리 run 이 없으면 그 run 자신의 이름. `doc_msg` 는 뿌리 run 의 `status_msg` 원문.
        파일 크기(`size_bytes`)를 파이썬에서 읽음. JSON 보장이 없어 SQL 에서 캐스팅하지 않기 때문.
        """
        return self._conn.execute(
            """
            WITH stage_table AS (
                SELECT * FROM unnest(
                    %(seqs)s::int[], %(components)s::text[], %(modules)s::text[],
                    %(run_types)s::text[], %(stage_ids)s::text[]
                ) AS t(seq, component_nm, module_nm, run_type, stage_id)
            ), ranked AS (
                SELECT r.*, count(*) OVER w AS attempt_count,
                       row_number() OVER (
                           PARTITION BY job_id, module_id, run_id ORDER BY attempt_seq DESC
                       ) AS rank
                  FROM ardp.orc_run r
                 WHERE r.job_id = ANY(%(job_ids)s::bigint[])
                WINDOW w AS (PARTITION BY job_id, module_id, run_id)
            )
            SELECT s.stage_id, r.job_id, r.run_id, r.attempt_seq, r.doc_id, r.attempt_count,
                   coalesce(doc.name, r.input_name) AS input_name, doc.status_msg AS doc_msg,
                   r.status, r.created_at, r.requested_at, r.completed_at,
                   CASE WHEN (%(include_points)s OR s.stage_id = 'semantic')
                             AND r.status = 'COMPLETED' AND s.stage_id = ANY(%(step_stages)s)
                             AND r.status_msg IS JSON OBJECT
                        THEN CASE WHEN %(include_points)s THEN r.status_msg::jsonb
                                  WHEN s.stage_id = 'semantic' THEN jsonb_build_object(
                                      'chunk_count', (
                                          SELECT CASE WHEN jsonb_typeof(chunks) = 'array'
                                                      THEN jsonb_array_length(chunks) END
                                            FROM (SELECT jsonb_path_query_first(r.status_msg::jsonb,
                                                'strict $.steps[*] ? (@.name == "chunks").chunks',
                                                '{}'::jsonb, true) AS chunks) chunk_info
                                      ))
                             END END AS info
              FROM ranked r
              JOIN ardp.orc_component_module m ON m.module_id = r.module_id
              JOIN ardp.orc_component c ON c.component_id = m.component_id
              JOIN stage_table s ON s.component_nm = c.component_nm
                                AND s.module_nm = m.module_nm
              LEFT JOIN LATERAL (
                    SELECT coalesce(d.input_name, regexp_replace(d.input_uri, '^.*/', '')) AS name,
                           d.status_msg
                      FROM ardp.orc_run d
                     WHERE %(include_points)s AND d.run_id = r.doc_id
                     ORDER BY d.attempt_seq DESC
                     LIMIT 1
              ) doc ON true
             WHERE r.rank = 1
             ORDER BY r.job_id, s.seq, r.created_at, r.run_id, r.attempt_seq
            """,
            {
                **as_arrays(),
                "job_ids": list(job_ids),
                "step_stages": list(STEP_STAGES),
                "include_points": include_points,
            },
        ).fetchall()

    def processing_intervals(
        self, spans: dict[str, tuple[datetime, datetime]]
    ) -> list[dict[str, Any]]:
        """단계별 시간대와 겹치는 처리 구간. 모든 Job 의 성공 시도에서 계보 step 시각으로 만듦.

        처리 단위는 의미 분석이 Chunk, 나머지가 run. 구간은 그 단위 step 들의
        [가장 이른 `started_at`, 가장 늦은 `ended_at`]. 시각 형식이 틀린 step 은 무시.
        시간대 필터는 `requested_at` · `completed_at` 으로 걸러 계보 JSON 을 펼칠 행을 줄임 —
        계보 시각은 늘 그 둘 사이라 빠지는 구간이 없음.

        Args:
            spans: `stage_id` 별 [시작, 끝]. `concurrency.span_of` 의 결과.
        """
        if not spans:
            return []
        stamp = (
            "CASE WHEN {v} ~ '^\\d{{4}}-\\d{{2}}-\\d{{2}}[T ]\\d{{2}}:\\d{{2}}'"
            " THEN ({v})::timestamptz END"
        )
        started = stamp.format(v="step->>'started_at'")
        ended = stamp.format(v="step->>'ended_at'")
        return self._conn.execute(
            f"""
            WITH stage_table AS (
                SELECT * FROM unnest(
                    %(seqs)s::int[], %(components)s::text[], %(modules)s::text[],
                    %(run_types)s::text[], %(stage_ids)s::text[]
                ) AS t(seq, component_nm, module_nm, run_type, stage_id)
            ), windows AS (
                SELECT * FROM unnest(
                    %(window_stages)s::text[], %(window_starts)s::timestamptz[],
                    %(window_ends)s::timestamptz[]
                ) AS w(stage_id, from_at, to_at)
            ), runs AS (
                SELECT s.stage_id, r.run_id, r.attempt_seq, r.status_msg::jsonb AS info
                  FROM ardp.orc_run r
                  JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                  JOIN ardp.orc_component c ON c.component_id = m.component_id
                  JOIN stage_table s
                    ON s.component_nm = c.component_nm AND s.module_nm = m.module_nm
                  JOIN windows w ON w.stage_id = s.stage_id
                 WHERE r.status = 'COMPLETED' AND r.status_msg IS JSON OBJECT
                   AND r.requested_at < w.to_at AND r.completed_at > w.from_at
            ), top AS (
                SELECT runs.stage_id, runs.run_id, runs.attempt_seq, top.step
                  FROM runs
                 CROSS JOIN LATERAL jsonb_array_elements(
                       CASE WHEN jsonb_typeof(runs.info->'steps') = 'array'
                            THEN runs.info->'steps' ELSE '[]'::jsonb END) AS top(step)
            ), steps AS (
                SELECT stage_id, run_id, attempt_seq, NULL::bigint AS chunk, step
                  FROM top WHERE stage_id <> 'semantic'
                UNION ALL
                SELECT top.stage_id, top.run_id, top.attempt_seq, chunk.n, nested.step
                  FROM top
                 CROSS JOIN LATERAL jsonb_array_elements(
                       CASE WHEN jsonb_typeof(top.step->'chunks') = 'array'
                            THEN top.step->'chunks' ELSE '[]'::jsonb END
                   ) WITH ORDINALITY AS chunk(item, n)
                 CROSS JOIN LATERAL jsonb_array_elements(
                       CASE WHEN jsonb_typeof(chunk.item->'steps') = 'array'
                            THEN chunk.item->'steps' ELSE '[]'::jsonb END) AS nested(step)
                 WHERE top.stage_id = 'semantic' AND top.step->>'name' = 'chunks'
            )
            SELECT stage_id, min({started}) AS started_at, max({ended}) AS ended_at
              FROM steps
             GROUP BY stage_id, run_id, attempt_seq, chunk
            HAVING min({started}) IS NOT NULL AND max({ended}) IS NOT NULL
            """,
            {
                **as_arrays(),
                "window_stages": list(spans),
                "window_starts": [start for start, _ in spans.values()],
                "window_ends": [end for _, end in spans.values()],
            },
        ).fetchall()

    def job_throughput(self, *, since: date, tz: str) -> dict[date, dict[str, int]]:
        """날짜별로 닫힌 Job 수 — `{날짜: {"done": n, "failed": n}}`. 닫힌 Job 이 없는 날은 없다.

        날짜는 `tz` 의 달력이다 — 화면을 보는 사람의 하루로 끊는다. 닫힌 시각은
        `status_changed_at` 이라, 다시 돌려 닫힌 Job 은 마지막에 닫힌 날에 한 번 세진다.
        """
        rows = self._conn.execute(
            """
            SELECT (status_changed_at AT TIME ZONE %(tz)s)::date AS day, status, count(*) AS n
              FROM ardp.orc_job
             WHERE status = ANY(%(closed)s)
               AND (status_changed_at AT TIME ZONE %(tz)s)::date >= %(since)s
             GROUP BY 1, 2
            """,
            {
                "tz": tz,
                "since": since,
                "closed": [JobStatus.DONE.value, JobStatus.FAILED.value],
            },
        ).fetchall()
        days: dict[date, dict[str, int]] = {}
        for row in rows:
            key = "done" if row["status"] == JobStatus.DONE.value else "failed"
            days.setdefault(row["day"], {"done": 0, "failed": 0})[key] = int(row["n"])
        return days

    def retried_runs(self) -> tuple[int, int]:
        """`(실패 뒤 다시 시도된 run 수, 전체 run 수)` — 재시도율의 재료.

        시도가 둘 이상이고 그중 실패가 있는 run 만 센다. 범위 재수행이 연 새 시도는
        실패 없이도 번호가 올라가므로 시도 번호만으로 세면 재수행이 재시도로 잡힌다.
        """
        row = self._conn.execute(
            """
            SELECT count(*) AS total,
                   count(*) FILTER (WHERE attempts > 1 AND had_failure) AS retried
              FROM (SELECT count(*) AS attempts, bool_or(status = %s) AS had_failure
                      FROM ardp.orc_run GROUP BY run_id) t
            """,
            (RunStatus.FAILED.value,),
        ).fetchone()
        return int(row["retried"]), int(row["total"])

    # ── ⑥ Job 생애 ─────────────────────────────────────────────────

    def create_job(
        self,
        *,
        title: str,
        parameters: dict | None,
        supersedes_job_id: int | None = None,
        priority: int = 0,
        review_stages: Sequence[str] = (),
    ) -> int:
        """Job 을 `DRAFT` 로 만듦 (`OR-IF-003`). 대상 등록은 `open_run(REGISTERED)`.

        - `DRAFT` 가 기본 — 저장만 하고 닫은 Job 이 밤사이 혼자 돌면 안 됨
        - `parameters` 는 **해석하지 않고 보관.** 컴포넌트로 그대로 넘어감
        - `supersedes_job_id` 는 데이터의 버전 사슬 (ddl/009). 존재 검증은 호출자가 한다
        - `review_stages` 는 검토가 걸린 칸 (ddl/023). 칸 이름 검증은 호출자 담당
        """
        row = self._conn.execute(
            "INSERT INTO ardp.orc_job"
            " (title, status, parameters, supersedes_job_id, priority, review_stages)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING job_id",
            (
                title,
                JobStatus.DRAFT.value,
                Json(parameters or {}),
                supersedes_job_id,
                priority,
                list(review_stages),
            ),
        ).fetchone()
        return int(row["job_id"])

    # ── 등록 — 사본을 굳히고 대상을 펼친다 ──────────────────────────
    #
    # 아래 넷은 **커넥터 소유 테이블을 읽는다** (`scans` · `scan_items` ·
    # `connections`). 두 컴포넌트가 같은 `ardp` 스키마를 쓰기로 한 결정이고,
    # 그 대가로 등록이 왕복 없이 한 트랜잭션에서 끝난다.
    #
    # **읽기 전용이다.** 저쪽 테이블에 쓰지 않는다 — 소유가 두 곳이 되면
    # 어느 쪽이 마지막에 썼는지 알 수 없게 된다.

    def scans_for_registration(self, scan_ids: Sequence[int]) -> list[ScanRef]:
        """등록 «전» 검증에 필요한 것만 — 상태와 선택 건수, 그리고 어느 커넥션인가.

        여기서 안 거르면 대상 0건짜리 Job 이 저장됐다가 시작한 뒤에 닫힌다.
        사용자는 이유를 두 번 찾게 된다.

        `con_connections` 를 조인하는 이유는 그 커넥션이 원천용인지도 같이 보기
        위해서다. 목적지는 입구에서 방향을 보는데 원천은 안 보면 검사가 한쪽만
        있는 셈이다.
        """
        rows = self._conn.execute(
            """
            SELECT s.scan_id, s.status, s.connection_id,
                   c.direction_type AS connection_direction_type,
                   count(*) FILTER (WHERE i.is_selected) AS selected_count
              FROM ardp.con_scans s
              JOIN ardp.con_connections c ON c.connection_id = s.connection_id
              LEFT JOIN ardp.con_scan_items i ON i.scan_id = s.scan_id
             WHERE s.scan_id = ANY(%(scan_ids)s)
             GROUP BY s.scan_id, s.status, s.connection_id, c.direction_type
            """,
            {"scan_ids": list(scan_ids)},
        ).fetchall()
        return [
            ScanRef(
                scan_id=int(r["scan_id"]),
                status=str(r["status"]),
                connection_id=int(r["connection_id"]),
                connection_direction_type=str(r["connection_direction_type"]),
                selected_count=int(r["selected_count"]),
            )
            for r in rows
        ]

    def snapshot_sources(self, job_id: int, scan_ids: Sequence[int]) -> int:
        """스캔들이 쓰는 커넥션을 Job 사본으로 굳힌다. 만든 행 수 반환.

        - **커넥션당 한 행**이다. 스캔 셋이 같은 서버를 봐도 사본은 하나다 —
          `DISTINCT` 와 부분 유니크 인덱스가 함께 지킨다
        - 두 번 불러도 안전하다. 이미 있으면 `ON CONFLICT DO NOTHING`
        - **커밋 안 함.** 등록 한 트랜잭션에 같이 실린다
        """
        rows = self._conn.execute(
            """
            INSERT INTO ardp.orc_job_connection
                (job_id, direction_type, origin_connection_id, connection_nm,
                 connection_type, config, secret)
            SELECT DISTINCT %(job_id)s, 'source', c.connection_id, c.name,
                            c.connection_type, c.config, c.secret
              FROM ardp.con_scans s
              JOIN ardp.con_connections c ON c.connection_id = s.connection_id
             WHERE s.scan_id = ANY(%(scan_ids)s)
            ON CONFLICT DO NOTHING
              RETURNING job_connection_id
            """,
            {"job_id": job_id, "scan_ids": list(scan_ids)},
        ).fetchall()
        return len(rows)

    def connection_for_destination(self, connection_id: int) -> ConnectionRef | None:
        """목적지 후보 한 줄. 없으면 `None`.

        `config` 와 `secret` 은 안 읽는다 — 사본은 SQL 이 그대로 복사하므로 값이
        파이썬을 거칠 이유가 없고, 거치면 비밀번호가 로그에 실릴 자리가 하나 는다.
        """
        row = self._conn.execute(
            "SELECT connection_id, name, connection_type, direction_type"
            "  FROM ardp.con_connections WHERE connection_id = %(connection_id)s",
            {"connection_id": connection_id},
        ).fetchone()
        if row is None:
            return None
        return ConnectionRef(
            connection_id=int(row["connection_id"]),
            name=row["name"],
            connection_type=row["connection_type"],
            direction_type=row["direction_type"],
        )

    def snapshot_destination(self, job_id: int, destination_connection_id: int) -> int:
        """목적지 접속 정보를 Job 사본으로 굳힌다. `job_connection_id` 반환.

        **원천(`snapshot_sources`)과 같은 모양이다.** 등록 요청은 번호 하나만 주고,
        실제 값은 `con_connections` 에서 그대로 복사한다. 전에는 요청 본문이 곧
        원본이라 같은 목적지를 Job 마다 다시 입력해야 했다.
        """
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_job_connection
                (job_id, direction_type, origin_connection_id, connection_nm,
                 connection_type, config, secret)
            SELECT %(job_id)s, 'destination', c.connection_id, c.name,
                   c.connection_type, c.config, c.secret
              FROM ardp.con_connections c
             WHERE c.connection_id = %(destination_connection_id)s
               AND c.direction_type = 'destination'
              RETURNING job_connection_id
            """,
            {"job_id": job_id, "destination_connection_id": destination_connection_id},
        ).fetchone()
        assert row is not None, (
            f"destination_connection_id={destination_connection_id} 가 없거나 destination "
            "방향이 아니다 — 입구에서 먼저 걸렀어야 한다"
        )
        return int(row["job_connection_id"])

    def register_targets(
        self,
        *,
        job_id: int,
        module_id: int,
        run_type: str,
        scan_ids: Sequence[int],
        namespace: str,
    ) -> int:
        """선택된 항목을 1단계 run 으로 펼친다. 만든 run 수 반환.

        **한 문장이다.** 대상이 수만 건이라 행마다 파이썬을 왕복하면 등록 요청
        하나가 그만큼 걸리고, 중간에 끊기면 run 이 일부만 생긴 Job 이 남는다.
        `run_id` 를 DB 가 계산하는 이유가 이것이다 (`schema/ddl/002_run_identity.sql`).

        - `input_uri` 는 `scan_items.source_path` **그대로**다. FTP 는 경로,
          PostgreSQL 은 `schema.table` 이라 감쌌다 벗기면 유형별 변환이 하나 생긴다
        - `DISTINCT ON (run_id)` 은 두 스캔에 같은 대상이 겹치는 경우다. 이름이 서로
          다를 수 있으므로 접는 기준을 명시하고, 나중 스캔의 이름을 남긴다
        - `input_name` 은 `scan_items.name` 의 사본이다. 재스캔이 원본을 지우므로
          읽는 시점에 조인할 수 없다 (설계서 2절)
        - `snapshot_sources()` 를 **먼저** 불러야 한다. 사본이 없으면 조인이 비어
          run 이 0건이 된다
        - `doc_id` 는 자기 `run_id` 다 — 수집 run 이 문서의 뿌리다 (017)
        - **커밋 안 함.** 등록 한 트랜잭션에 같이 실린다
        """
        rows = self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, input_name,
                                  job_connection_id, doc_id)
            SELECT DISTINCT ON (t.run_id)
                   t.run_id, 1, %(job_id)s, %(module_id)s,
                   %(run_type)s, %(registered)s, t.source_path, t.name,
                   t.job_connection_id, t.run_id
              FROM (
                    SELECT ardp.run_identity(%(ns)s::uuid, %(job_id)s, %(module_id)s,
                                             jc.job_connection_id, i.source_path) AS run_id,
                           i.source_path, i.name, i.scan_id, jc.job_connection_id
                      FROM ardp.con_scan_items i
                      JOIN ardp.con_scans s ON s.scan_id = i.scan_id
                      JOIN ardp.orc_job_connection jc
                        ON jc.job_id = %(job_id)s
                       AND jc.direction_type = 'source'
                       AND jc.origin_connection_id = s.connection_id
                     WHERE i.scan_id = ANY(%(scan_ids)s)
                       AND i.is_selected
                   ) t
             ORDER BY t.run_id, t.scan_id DESC
            ON CONFLICT DO NOTHING
              RETURNING run_id
            """,
            {
                "ns": namespace,
                "job_id": job_id,
                "module_id": module_id,
                "run_type": run_type,
                "registered": RunStatus.REGISTERED.value,
                "scan_ids": list(scan_ids),
            },
        ).fetchall()
        return len(rows)

    # ── 재실행 — 옛 Job 의 사본과 대상을 새 Job 으로 옮긴다 ────────────
    #
    # 스캔을 다시 읽지 않는다. Job 은 자기 `scan_ids` 를 저장하지 않고, 스캔은 재스캔 ·
    # 삭제로 바뀌거나 사라진다. 옛 Job 이 «실제로 돌린» 사본과 1단계 run 이 대상의
    # 정본이다 — 같은 데이터를 새 코드 · 새 옵션으로 다시 만드는 것이 재실행이기 때문.

    def copy_connections(self, from_job_id: int, to_job_id: int) -> dict[int, int]:
        """옛 Job 의 접속 정보 사본을 새 Job 으로 복사한다. `{옛 번호: 새 번호}` 반환.

        - 값은 SQL 이 그대로 복사한다. `config` · `secret` 이 파이썬을 거치지 않게
          번호만 돌린다 (`connection_for_destination` 과 같은 이유)
        - 지금의 `con_connections` 가 아니라 **옛 사본**을 복사한다. 그사이 Connection 이
          바뀌었거나 지워졌어도 옛 판과 같은 원천을 본다
        - **커밋 안 함.** 재실행 한 트랜잭션에 같이 실린다
        """
        ids = self._conn.execute(
            "SELECT job_connection_id FROM ardp.orc_job_connection"
            " WHERE job_id = %s ORDER BY job_connection_id",
            (from_job_id,),
        ).fetchall()
        mapping: dict[int, int] = {}
        for row in ids:
            old_id = int(row["job_connection_id"])
            made = self._conn.execute(
                """
                INSERT INTO ardp.orc_job_connection
                    (job_id, direction_type, origin_connection_id, connection_nm,
                     connection_type, config, secret)
                SELECT %(to_job_id)s, direction_type, origin_connection_id, connection_nm,
                       connection_type, config, secret
                  FROM ardp.orc_job_connection
                 WHERE job_connection_id = %(old_id)s
                  RETURNING job_connection_id
                """,
                {"to_job_id": to_job_id, "old_id": old_id},
            ).fetchone()
            mapping[old_id] = int(made["job_connection_id"])
        return mapping

    def register_rerun_targets(
        self,
        *,
        from_job_id: int,
        job_id: int,
        module_id: int,
        run_type: str,
        connection_map: dict[int, int],
        namespace: str,
    ) -> int:
        """옛 Job 의 1단계 run 을 새 Job 의 1단계 run 으로 펼친다. 만든 run 수 반환.

        `register_targets` 와 같은 모양이고 원천만 다르다 — 스캔 항목 대신 옛 run 의
        `input_uri` · `input_name` 을 읽는다. 시도가 여럿이면 마지막 시도의 이름을 남긴다.
        `run_id` 는 새 `job_id` 와 새 사본 번호로 DB 가 다시 계산한다.

        원천 사본을 가리키지 않는 옛 run 은 건너뛴다. 1단계 run 은 등록 때 늘 사본을
        가리키므로 정상 경로에서는 없는 경우다.
        """
        rows = self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, input_name,
                                  job_connection_id, doc_id)
            SELECT DISTINCT ON (t.run_id)
                   t.run_id, 1, %(job_id)s, %(module_id)s,
                   %(run_type)s, %(registered)s, t.input_uri, t.input_name,
                   t.job_connection_id, t.run_id
              FROM (
                    SELECT ardp.run_identity(%(ns)s::uuid, %(job_id)s, %(module_id)s,
                                             m.new_id, r.input_uri) AS run_id,
                           r.input_uri, r.input_name, r.attempt_seq,
                           m.new_id AS job_connection_id
                      FROM ardp.orc_run r
                      JOIN unnest(%(old_ids)s::bigint[], %(new_ids)s::bigint[])
                           AS m(old_id, new_id) ON m.old_id = r.job_connection_id
                     WHERE r.job_id = %(from_job_id)s
                       AND r.module_id = %(module_id)s
                   ) t
             ORDER BY t.run_id, t.attempt_seq DESC
            ON CONFLICT DO NOTHING
              RETURNING run_id
            """,
            {
                "ns": namespace,
                "job_id": job_id,
                "from_job_id": from_job_id,
                "module_id": module_id,
                "run_type": run_type,
                "registered": RunStatus.REGISTERED.value,
                "old_ids": list(connection_map),
                "new_ids": list(connection_map.values()),
            },
        ).fetchall()
        return len(rows)

    def job_connection(self, job_connection_id: int) -> JobConnection | None:
        """사본 한 줄. 없으면 `None` — 「없다」와 「고장」은 별개다."""
        row = self._conn.execute(
            _JOB_CONNECTION_COLUMNS + " WHERE job_connection_id = %s",
            (job_connection_id,),
        ).fetchone()
        return to_job_connection(row) if row else None

    def destination_of(self, job_id: int) -> JobConnection | None:
        """그 Job 의 목적지 사본. 목적지로 보내는 단계를 열어도 되는지가 이것으로 갈린다."""
        row = self._conn.execute(
            _JOB_CONNECTION_COLUMNS + " WHERE job_id = %s AND direction_type = 'destination'",
            (job_id,),
        ).fetchone()
        return to_job_connection(row) if row else None

    def start_job(self, job_id: int) -> bool:
        """`DRAFT` → `RUNNING` (`OR-IF-004`). 조건부 UPDATE 라 두 번 눌러도 1행."""
        row = self._conn.execute(
            "UPDATE ardp.orc_job SET status = %s, status_changed_at = now()"
            " WHERE job_id = %s AND status = %s RETURNING job_id",
            (JobStatus.RUNNING.value, job_id, JobStatus.DRAFT.value),
        ).fetchone()
        return row is not None

    def delete_job(self, job_id: int) -> bool:
        """Job 한 건을 지운다. 지웠으면 `True`.

        딸린 행은 FK 가 지운다 — `orc_run` · `orc_job_connection` · `orc_run_edge` 가
        `ON DELETE CASCADE` 다. 버전 사슬(`supersedes_job_id`)은 `ON DELETE SET NULL`
        이라 이 Job 을 잇던 다음 판은 남고 사슬만 끊긴다.

        돌고 있는 Job 은 여기서 막지 않는다 — 상태 판단은 서비스의 몫이고, 이
        메서드는 두 번 불러도 두 번째가 `False` 인 것만 보장한다.
        """
        row = self._conn.execute(
            "DELETE FROM ardp.orc_job WHERE job_id = %s RETURNING job_id",
            (job_id,),
        ).fetchone()
        return row is not None

    def job(self, job_id: int) -> Job | None:
        row = self._conn.execute(
            "SELECT job_id, title, status, status_msg, parameters, created_at,"
            " supersedes_job_id, priority, rerun_to_stage, rerun_started_at, standby_stages,"
            " review_stages FROM ardp.orc_job WHERE job_id = %s",
            (job_id,),
        ).fetchone()
        return to_job(row) if row else None

    def job_versions(self, job_id: int, *, component_nm: str, module_nm: str) -> list[JobVersion]:
        """이 Job 이 속한 버전 «계열» 전부 — 뿌리까지 올라가서 자손 전부를 내려온다 (`OR-IF-008`).

        `(component_nm, module_nm)` 은 발행 단계 — `published_at` 은 그 단계 run 의 마지막
        `COMPLETED` 시각이다. 표(`PIPELINE`)는 여기서 모르므로 호출자가 준다.
        생성 순이다. 모르는 Job 이면 빈 목록.
        """
        rows = self._conn.execute(
            """
            WITH RECURSIVE up AS (
                SELECT job_id, supersedes_job_id FROM ardp.orc_job WHERE job_id = %(job_id)s
                UNION
                SELECT j.job_id, j.supersedes_job_id
                  FROM ardp.orc_job j JOIN up ON j.job_id = up.supersedes_job_id
            ), family AS (
                SELECT job_id FROM up WHERE supersedes_job_id IS NULL
                UNION
                SELECT j.job_id FROM ardp.orc_job j JOIN family f ON j.supersedes_job_id = f.job_id
            )
            SELECT j.job_id, j.title, j.status, j.supersedes_job_id, j.created_at,
                   (SELECT max(r.completed_at)
                      FROM ardp.orc_run r
                      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                      JOIN ardp.orc_component c ON c.component_id = m.component_id
                     WHERE r.job_id = j.job_id AND r.status = %(completed)s
                       AND c.component_nm = %(component_nm)s
                       AND m.module_nm = %(module_nm)s) AS published_at,
                   (SELECT d.connection_nm FROM ardp.orc_job_connection d
                     WHERE d.job_id = j.job_id AND d.direction_type = 'destination'
                     LIMIT 1) AS destination
              FROM ardp.orc_job j JOIN family USING (job_id)
             ORDER BY j.created_at, j.job_id
            """,
            {
                "job_id": job_id,
                "completed": RunStatus.COMPLETED.value,
                "component_nm": component_nm,
                "module_nm": module_nm,
            },
        ).fetchall()
        return [to_job_version(r) for r in rows]

    def jobs_to_activate(self, *, limit: int) -> list[int]:
        """시작해야 할 Job — `RUNNING` 인데 `REGISTERED` run 이 남아 있는 것.

        `DRAFT` 는 제외 — 사용자가 「시작」을 눌러야 `RUNNING`.
        """
        rows = self._conn.execute(
            """
            SELECT DISTINCT j.job_id FROM ardp.orc_job j
              JOIN ardp.orc_run r ON r.job_id = j.job_id
             WHERE j.status = %(running)s AND r.status = %(registered)s
             ORDER BY j.job_id
             LIMIT %(limit)s
            """,
            {
                "running": JobStatus.RUNNING.value,
                "registered": RunStatus.REGISTERED.value,
                "limit": limit,
            },
        ).fetchall()
        return [int(r["job_id"]) for r in rows]

    def jobs_without_runs(self, *, limit: int) -> list[int]:
        """`RUNNING` 인데 run 이 **0건**인 Job — 대상 없이 시작을 누른 것.

        닫지 않으면 영구 후보로 남는다 (`OR-103`) — `abort_job()` 담당.
        """
        rows = self._conn.execute(
            """
            SELECT j.job_id FROM ardp.orc_job j
             WHERE j.status = %(running)s
               AND NOT EXISTS (SELECT 1 FROM ardp.orc_run r WHERE r.job_id = j.job_id)
             ORDER BY j.created_at
             LIMIT %(limit)s
            """,
            {"running": JobStatus.RUNNING.value, "limit": limit},
        ).fetchall()
        return [int(r["job_id"]) for r in rows]

    def settle_job(self, job_id: int) -> bool:
        """Job 에 열린 run 이 하나도 없으면 `DONE`. 닫았으면 `True`.

        - **커밋 안 함.** 콜백 트랜잭션에 같이 실림
        - 조건부 UPDATE 라 두 콜백이 동시에 불러도 1행만 바뀜
        - 이게 없으면 Job 이 영원히 `RUNNING` — 화면은 멀쩡한데 끝난 줄 아무도 모름
        - **부르는 곳은 run 이 terminal 이 되는 네 자리뿐** (`OR-101`)
        - 019 — 열린 run 이 남았는데 **전부 `STANDBY`** 면 `RUNNING → STANDBY`(검수 대기).
          `STANDBY` Job 도 반려로 열린 run 이 없어지면 여기서 `DONE` 이 된다
        """
        row = self._conn.execute(
            """
            UPDATE ardp.orc_job
               SET status = %(done)s, status_changed_at = now()
             WHERE job_id = %(job_id)s
               AND status = ANY(%(live)s)
               AND NOT EXISTS (
                   SELECT 1 FROM ardp.orc_run r
                    WHERE r.job_id = %(job_id)s AND r.status = ANY(%(open)s)
               )
         RETURNING job_id
            """,
            {
                "done": JobStatus.DONE.value,
                "live": [JobStatus.RUNNING.value, JobStatus.STANDBY.value],
                "job_id": job_id,
                "open": [s.value for s in RUN_OPEN],
            },
        ).fetchone()
        if row is not None:
            return True
        #: 열린 run 이 전부 검수 대기면 Job 도 검수 대기다 — 검수 요청 목록이 이 상태로 거른다.
        self._conn.execute(
            """
            UPDATE ardp.orc_job
               SET status = %(standby)s, status_changed_at = now()
             WHERE job_id = %(job_id)s
               AND status = %(running)s
               AND EXISTS (SELECT 1 FROM ardp.orc_run r
                            WHERE r.job_id = %(job_id)s AND r.status = %(standby)s)
               AND NOT EXISTS (SELECT 1 FROM ardp.orc_run r
                                WHERE r.job_id = %(job_id)s AND r.status = ANY(%(moving)s))
            """,
            {
                "standby": JobStatus.STANDBY.value,
                "running": JobStatus.RUNNING.value,
                "job_id": job_id,
                "moving": [s.value for s in RUN_OPEN if s is not RunStatus.STANDBY],
            },
        )
        return False

    def abort_job(self, job_id: int, reason: str) -> bool:
        """Job 을 `FAILED` 로 닫고 사유를 남김. 조건부 UPDATE 라 두 번 불러도 1행.

        쓰는 곳 둘 — 대상 0건(`OR-103`) · 발행 단계의 목적지 없음(`OR-203`).
        둘 다 「성공도 실패도 아니지만 열어 둘 이유가 없음」.
        """
        row = self._conn.execute(
            """
            UPDATE ardp.orc_job
               SET status = %(failed)s, status_msg = %(reason)s, status_changed_at = now()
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

    # ── ⑦ 계보 — 실행 «사이»의 관계 (ddl/007) ───────────────────────
    #
    # 시도 이력은 run 행이 말한다. 여기는 「이 run 은 어느 run 의 산출물을 먹었나」다.
    # **다음 run 을 INSERT 하는 그 트랜잭션에서 쓴다** — 커밋은 호출자 담당.

    def link_inputs(self, child: Run, parents: Sequence[Run]) -> int:
        """자식 시도가 부모 시도들의 산출물을 입력으로 받았다고 기록. 만든 간선 수 반환.

        - 부모는 **성공한 시도**여야 하고 `output_uri` 가 있어야 한다 — 실패한 부모는
          줄 것이 없다. 조용히 넘기지 않고 멈춘다
        - 같은 Job 이어야 한다 — DB 의 FK 도 거절하지만 사유를 먼저 말한다
        - 두 번 불러도 행은 하나 (`ON CONFLICT DO NOTHING`) — 배리어의 형제 콜백이
          같은 자식을 두 번 열어도 간선은 한 벌이다
        - 앞→뒤 방향은 호출자(`external.open_next`)가 표로 보장한다 — 부모는 언제나
          `PIPELINE` 의 바로 앞 단계다
        """
        made = 0
        for parent in parents:
            if parent.job_id != child.job_id or parent.run_id == child.run_id:
                raise ValueError(
                    f"{child.run_id}: 간선은 같은 Job 의 «다른» run 사이에만 놓인다"
                    f" (부모 {parent.run_id}, Job {parent.job_id} → {child.job_id})"
                )
            if parent.status is not RunStatus.COMPLETED or not parent.output_uri:
                raise ValueError(
                    f"{child.run_id}: 부모 {parent.run_id} 가 성공한 시도가 아니거나 산출물이 없다"
                )
            row = self._conn.execute(
                """
                INSERT INTO ardp.orc_run_edge
                    (job_id, parent_run_id, parent_attempt_seq,
                     child_run_id, child_attempt_seq, input_uri)
                VALUES (%(job_id)s, %(parent)s, %(parent_seq)s, %(child)s, %(child_seq)s, %(uri)s)
                ON CONFLICT DO NOTHING
                  RETURNING child_run_id
                """,
                {
                    "job_id": child.job_id,
                    "parent": parent.run_id,
                    "parent_seq": parent.attempt_seq,
                    "child": child.run_id,
                    "child_seq": child.attempt_seq,
                    "uri": parent.output_uri,
                },
            ).fetchone()
            made += 1 if row is not None else 0
        return made

    def copy_input_edges(self, run_id: str, source_seq: int, target_seq: int) -> int:
        """재시도가 같은 부모의 같은 산출물을 다시 먹는다 — 입력 간선을 새 시도로 복사."""
        cursor = self._conn.execute(
            """
            INSERT INTO ardp.orc_run_edge
                (job_id, parent_run_id, parent_attempt_seq,
                 child_run_id, child_attempt_seq, input_uri)
            SELECT job_id, parent_run_id, parent_attempt_seq, child_run_id, %(target)s, input_uri
              FROM ardp.orc_run_edge
             WHERE child_run_id = %(run_id)s AND child_attempt_seq = %(source)s
            ON CONFLICT DO NOTHING
            """,
            {"run_id": run_id, "source": source_seq, "target": target_seq},
        )
        return cursor.rowcount

    def run_edges(self, run_id: str) -> list[RunEdge]:
        """이 run 이 부모이거나 자식인 간선 전부 — 시도별로."""
        rows = self._conn.execute(
            _EDGE_COLUMNS + " WHERE parent_run_id = %(run_id)s OR child_run_id = %(run_id)s"
            " ORDER BY parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq",
            {"run_id": run_id},
        ).fetchall()
        return [to_edge(r) for r in rows]

    def roots_of(self, run_ids: Sequence[str], *, root_module_id: int) -> dict[str, str]:
        """run 마다 계보의 뿌리 — 간선을 거슬러 올라가 닿는 1단계 run. 문서의 신원이다.

        뿌리는 1단계(수집, `root_module_id`) run 이고 그 `run_id` 가 `document_id` 가 된다.
        부모가 없는 run 이 다 뿌리는 아니다 — 판 스냅샷 run 도 의미 분석의 부모지만
        문서가 아니다. 시도마다 간선이 복사돼 있어도 run 단위로 접으므로 뿌리는 하나다.
        둘 이상이면 배리어를 지나온 run 이라 «한 문서»가 아니다 — 조용히 하나를 고르지 않고 멈춘다.
        """
        if not run_ids:
            return {}
        rows = self._conn.execute(
            """
            WITH RECURSIVE up(start_id, run_id) AS (
                SELECT id, id FROM unnest(%(ids)s::uuid[]) AS id
                UNION
                SELECT up.start_id, e.parent_run_id
                  FROM up JOIN ardp.orc_run_edge e ON e.child_run_id = up.run_id
            )
            SELECT DISTINCT up.start_id::text AS start_id, up.run_id::text AS root_id
              FROM up
              JOIN ardp.orc_run r ON r.run_id = up.run_id AND r.module_id = %(root)s
            """,
            {"ids": list(run_ids), "root": root_module_id},
        ).fetchall()
        roots: dict[str, str] = {}
        for row in rows:
            start, root = row["start_id"], row["root_id"]
            if roots.setdefault(start, root) != root:
                raise ValueError(f"{start}: 뿌리가 둘 이상이다 — 한 문서의 run 이 아니다")
        return roots

    def job_edges(self, job_id: int, *, limit: int) -> list[RunEdge]:
        """Job 의 간선 전부 — `limit + 1` 을 달라고 하면 잘렸는지를 호출자가 안다."""
        rows = self._conn.execute(
            _EDGE_COLUMNS + " WHERE job_id = %(job_id)s"
            " ORDER BY parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq"
            " LIMIT %(limit)s",
            {"job_id": job_id, "limit": limit},
        ).fetchall()
        return [to_edge(r) for r in rows]

    def root_runs(
        self,
        job_id: int,
        module_id: int,
        *,
        after_run_id: str | None,
        limit: int,
    ) -> list[Run]:
        """1단계 run 을 `run_id` 순으로 한 쪽 — 「문서 단위 계보」의 뿌리들.

        키셋 페이징이다. `after_run_id` 다음부터 `limit` 건. 순서가 `run_id`(UUID) 인 이유 —
        등록은 한 문장(`register_targets`)이라 `created_at` 이 전부 같아 그것으로는 쪽이
        안 갈린다. 화면은 이 순서를 «정렬»이 아니라 «쪽 번호» 로만 쓴다.
        """
        after = " AND r.run_id > %(after)s::uuid" if after_run_id else ""
        rows = self._conn.execute(
            f"""
            SELECT * FROM ({_LATEST}
             WHERE r.job_id = %(job_id)s AND r.module_id = %(module_id)s{after}
             ORDER BY r.run_id, r.attempt_seq DESC) t
             ORDER BY t.run_id
             LIMIT %(limit)s
            """,
            {"job_id": job_id, "module_id": module_id, "after": after_run_id, "limit": limit},
        ).fetchall()
        return [to_run(r) for r in rows]

    def runs_by_ids(self, job_id: int, run_ids: Sequence[str]) -> list[Run]:
        """그 Job 의 run 들 — 최신 시도 한 줄씩. 간선을 따라간 뒤 «누구인가»를 채우는 재료."""
        if not run_ids:
            return []
        rows = self._conn.execute(
            _LATEST + " WHERE r.job_id = %(job_id)s AND r.run_id = ANY(%(ids)s::uuid[])"
            " ORDER BY r.run_id, r.attempt_seq DESC",
            {"job_id": job_id, "ids": list(run_ids)},
        ).fetchall()
        return [to_run(r) for r in rows]

    def stage_edge_counts(self, job_id: int) -> list[dict[str, Any]]:
        """단계 짝마다 간선 수 — `(부모 단계) → (자식 단계)` 로 접은 것. Job 계보 그래프의 재료.

        run 짝을 세지 시도 짝을 세지 않는다 — 재시도가 간선을 복사하므로 시도로 세면
        재시도 한 번이 관계 하나를 둘로 보이게 한다.
        """
        rows = self._conn.execute(
            """
            SELECT pc.component_nm AS parent_component_nm, pm.module_nm AS parent_module_nm,
                   cc.component_nm AS child_component_nm,  cm.module_nm AS child_module_nm,
                   count(DISTINCT (e.parent_run_id, e.child_run_id)) AS n
              FROM ardp.orc_run_edge e
              JOIN ardp.orc_run pr ON pr.run_id = e.parent_run_id
                                  AND pr.attempt_seq = e.parent_attempt_seq
              JOIN ardp.orc_component_module pm ON pm.module_id = pr.module_id
              JOIN ardp.orc_component pc ON pc.component_id = pm.component_id
              JOIN ardp.orc_run cr ON cr.run_id = e.child_run_id
                                  AND cr.attempt_seq = e.child_attempt_seq
              JOIN ardp.orc_component_module cm ON cm.module_id = cr.module_id
              JOIN ardp.orc_component cc ON cc.component_id = cm.component_id
             WHERE e.job_id = %(job_id)s
             GROUP BY 1, 2, 3, 4
            """,
            {"job_id": job_id},
        ).fetchall()
        return [dict(r) for r in rows]

    def stage_runs(self, job_id: int, module_id: int) -> list[Run]:
        """그 Job 의 그 단계 run 전부 — run 마다 «최신 시도» 한 줄. 재개의 재료."""
        rows = self._conn.execute(
            _LATEST + " WHERE r.job_id = %s AND r.module_id = %s"
            " ORDER BY r.run_id, r.attempt_seq DESC",
            (job_id, module_id),
        ).fetchall()
        return [to_run(r) for r in rows]

    def completed_runs_in_stage(self, job_id: int, module_id: int) -> list[Run]:
        """그 Job 의 그 단계에서 성공한 run — 배리어가 여는 자식의 «부모들».

        `completed_in_stage()` 의 목록판이다. 같은 이유로 `lock_stage()` 뒤에 읽는다.
        """
        rows = self._conn.execute(
            f"""
            SELECT * FROM ({_LATEST}
             WHERE r.job_id = %(job_id)s AND r.module_id = %(module_id)s
             ORDER BY r.run_id, r.attempt_seq DESC) t
             WHERE t.status = %(completed)s
             ORDER BY t.created_at
            """,
            {"job_id": job_id, "module_id": module_id, "completed": RunStatus.COMPLETED.value},
        ).fetchall()
        return [to_run(r) for r in rows]

    # ── ⑧ 재개 — 백필이 부른다 ──────────────────────────────────────

    def retry_failed(
        self,
        run: Run,
        *,
        retry_budget: int,
        backfill_engine_run_id: str | None,
        reopened_by: str | None = None,
        include_aborted: bool = False,
    ) -> bool:
        """격리된(`FAILED`) run 에 새 시도 행과 새 예산을 준다. 만들었으면 `True`.

        - 논리 신원(`run_id`)은 그대로다 — 산출물 자리가 같고 중복 제출도 PK 가 막는다
        - `retry_limit = 지금 시도 + 예산` — 「몇 번째 시도까지」로 적는다. 3회 실패 뒤
          예산 3 을 주면 시도 4·5·6 이 허용된다
        - 입력 간선은 새 시도로 복사된다 — 같은 부모의 같은 산출물을 다시 먹는다
        - `FAILED` 가 아니면 아무것도 안 한다. 열린 시도가 있는 run 은 이미 돌고 있고,
          성공한 run 은 다시 계산하지 않는다 (재계산은 새 Job 이다)
        - 누가 열었나는 둘 중 하나다 — 엔진 백필이면 `backfill_engine_run_id`, 재실행 API 면
          `reopened_by` (012). 둘 다 `None` 이면 열린 경위가 없는 시도라 부르는 쪽이 틀렸다
        - `include_aborted` 면 접은(`ABORTED`) run 도 되살린다 — run 을 «짚어서» 다시 돌릴 때만
          쓴다. 단계 재실행은 접은 run 을 건너뛴다
        """
        if backfill_engine_run_id is None and reopened_by is None:
            raise ValueError(
                "retry_failed: backfill_engine_run_id 나 reopened_by 중 하나는 있어야 한다"
            )
        revivable = {RunStatus.FAILED} | ({RunStatus.ABORTED} if include_aborted else set())
        if run.status not in revivable:
            return False
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, input_name, job_connection_id,
                                  retry_limit, backfill_engine_run_id, reopened_by, doc_id)
                 VALUES (%(run_id)s, %(seq)s, %(job_id)s, %(module_id)s,
                         %(run_type)s, %(requested)s, %(input_uri)s, %(input_name)s,
                         %(job_connection_id)s, %(retry_limit)s, %(backfill_engine_run_id)s,
                         %(reopened_by)s, %(doc_id)s)
            ON CONFLICT DO NOTHING
              RETURNING attempt_seq
            """,
            {
                "run_id": run.run_id,
                "seq": run.attempt_seq + 1,
                "job_id": run.job_id,
                "module_id": run.module_id,
                "run_type": run.run_type,
                "requested": RunStatus.REQUESTED.value,
                "input_uri": run.input_uri,
                #: 이름도 접속 정보와 같은 이유로 옮긴다.
                "input_name": run.input_name,
                "job_connection_id": run.job_connection_id,
                "retry_limit": run.attempt_seq + retry_budget,
                "backfill_engine_run_id": backfill_engine_run_id,
                "reopened_by": reopened_by,
                "doc_id": run.doc_id,
            },
        ).fetchone()
        if row is None:
            return False
        self.copy_input_edges(run.run_id, run.attempt_seq, run.attempt_seq + 1)
        return True

    def republish(self, run: Run) -> int | None:
        """성공한 발행 run 에 새 시도를 연다 — 옛 버전으로 «되돌리기»의 실체 (`OR-IF-009`).

        `retry_failed` 의 거울이다 — 그쪽은 `FAILED` 에만, 여기는 `COMPLETED` 에만 연다.
        run_id 는 그대로(같은 Job · 같은 번들 · 같은 목적지), `attempt_seq + 1`. 입력 간선은
        새 시도로 복사된다. 열린 시도가 있으면 부분 유니크(`run_one_open_attempt_idx`)가
        막고 `None`. 만든 시도 번호를 돌려준다. 어느 단계인지는 호출자가 가린다 —
        발행이 아닌 단계를 다시 돌리는 것은 재계산이고, 재계산은 새 Job 이다.
        """
        if run.status is not RunStatus.COMPLETED:
            return None
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, job_connection_id, doc_id)
                 VALUES (%(run_id)s, %(seq)s, %(job_id)s, %(module_id)s,
                         %(run_type)s, %(requested)s, %(input_uri)s, %(job_connection_id)s,
                         %(doc_id)s)
            ON CONFLICT DO NOTHING
              RETURNING attempt_seq
            """,
            {
                "run_id": run.run_id,
                "seq": run.attempt_seq + 1,
                "job_id": run.job_id,
                "module_id": run.module_id,
                "run_type": run.run_type,
                "requested": RunStatus.REQUESTED.value,
                "input_uri": run.input_uri,
                "job_connection_id": run.job_connection_id,
                #: 발행은 n-file 이라 늘 None 이다. 그래도 옮긴다 — 시도마다 값이 같아야 한다.
                "doc_id": run.doc_id,
            },
        ).fetchone()
        if row is None:
            return None
        self.copy_input_edges(run.run_id, run.attempt_seq, run.attempt_seq + 1)
        return int(row["attempt_seq"])

    # ── ⑩ 배치 제어 — 보류 · 우선순위 · 큐 조회 (ddl/012, docs/design/0003) ─────
    #
    # 정책이 «사는» 곳은 `claim()` 의 `_CLAIMABLE` 과 `ORDER BY` 다. 여기는 그 둘이 읽는
    # 표와 컬럼을 고치고 보여 주는 자리다. 커밋은 호출자 담당.

    def holds(self, job_id: int) -> list[Hold]:
        """그 Job 의 보류 전부. 없으면 빈 목록 — 「보류 아님」이 기본이라 행이 없는 것이 정상."""
        rows = self._conn.execute(
            "SELECT job_id, module_id, held_at, held_by, reason FROM ardp.orc_job_hold"
            " WHERE job_id = %s ORDER BY module_id NULLS FIRST",
            (job_id,),
        ).fetchall()
        return [to_hold(r) for r in rows]

    def jobs_using_gd_group(self, gdb_job_id: str) -> list[dict]:
        """`parameters.gd_job_ids` 에 이 GD 그룹을 가진 Job. 상태 무관, `CANCELED` 포함.

        `parameters` 를 해석하지 않는 원칙의 유일한 예외. 읽기만 함
        (`docs/design/governance-data-structure.md` §2.2).
        """
        return self._conn.execute(
            "SELECT job_id, title, status FROM ardp.orc_job"
            " WHERE parameters -> 'gd_job_ids' ? %s ORDER BY job_id DESC",
            (gdb_job_id,),
        ).fetchall()

    def held_job_ids(self, job_ids: Sequence[int]) -> set[int]:
        """이 Job 들 중 보류 행이 하나라도 있는 것 — 목록 화면의 `held` 배지."""
        if not job_ids:
            return set()
        rows = self._conn.execute(
            "SELECT DISTINCT job_id FROM ardp.orc_job_hold WHERE job_id = ANY(%s)",
            (list(job_ids),),
        ).fetchall()
        return {int(r["job_id"]) for r in rows}

    def held_run_ids(self, runs: Sequence[Run]) -> set[str]:
        """이 run 들 중 «지금» 보류에 걸린 것 — 전송 직전 확인용 (`_sender`).

        선점과 전송 사이에 사람이 보류를 걸었으면 그 건은 보내지 않는다. 배치당 질의 한 번.
        """
        if not runs:
            return set()
        rows = self._conn.execute(
            f"""
            SELECT DISTINCT r.run_id FROM ardp.orc_run r
             WHERE r.run_id = ANY(%(ids)s) AND {_HELD}
            """,
            {"ids": [r.run_id for r in runs]},
        ).fetchall()
        return {str(r["run_id"]) for r in rows}

    def hold(
        self,
        job_id: int,
        module_id: int | None,
        *,
        held_by: str | None = None,
        reason: str | None = None,
    ) -> bool:
        """보류를 건다. `module_id=None` 이면 Job 전체. 이미 있으면 `False` 고 아무것도 안 바꾼다.

        같은 보류를 두 번 거는 것은 오류가 아니다 — 화면이 두 번 눌러도 상태는 하나다.
        """
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_job_hold (job_id, module_id, held_by, reason)
                 VALUES (%(job_id)s, %(module_id)s, %(held_by)s, %(reason)s)
            ON CONFLICT (job_id, COALESCE(module_id, 0)) DO NOTHING
              RETURNING job_id
            """,
            {"job_id": job_id, "module_id": module_id, "held_by": held_by, "reason": reason},
        ).fetchone()
        return row is not None

    def release_hold(self, job_id: int, module_id: int | None) -> int:
        """보류를 푼다. `module_id=None` 이면 Job 전체 보류 «만» — 단계 보류는 남는다.

        풀린 run 은 다음 센서 주기에 집힌다. 여기서 보내지 않는다 — 보내는 자리는 하나다.
        """
        if module_id is None:
            cur = self._conn.execute(
                "DELETE FROM ardp.orc_job_hold WHERE job_id = %s AND module_id IS NULL", (job_id,)
            )
        else:
            cur = self._conn.execute(
                "DELETE FROM ardp.orc_job_hold WHERE job_id = %s AND module_id = %s",
                (job_id, module_id),
            )
        return cur.rowcount

    def set_priority(self, job_id: int, priority: int) -> int | None:
        """우선순위를 바꾼다. 이전 값을 돌려준다. 모르는 Job 이면 `None`.

        다음 `claim()` 부터 반영된다. 이미 선점된 행은 그 배치대로 나간다 —
        정렬은 «집을 때»의 일이다.
        """
        row = self._conn.execute(
            """
            UPDATE ardp.orc_job j
               SET priority = %(priority)s
              FROM (SELECT job_id, priority AS previous
                      FROM ardp.orc_job WHERE job_id = %(job_id)s) o
             WHERE j.job_id = o.job_id
         RETURNING o.previous
            """,
            {"job_id": job_id, "priority": priority},
        ).fetchone()
        return int(row["previous"]) if row else None

    def queue_counts(self, module_id: int, *, stale_minutes: int) -> dict[str, int]:
        """그 모듈 큐의 «지금» — `waiting` · `claimed` · `held` · `running` · `failed_1h`.

        - `waiting` 은 `claim()` 이 지금 집을 수 있는 수다 — 같은 `_CLAIMABLE` 을 쓴다
        - `waiting + claimed + held` = 그 모듈의 `REQUESTED` 수. 셋은 서로 겹치지 않는다 —
          보류가 걸린 행은 선점됐어도 `held` 다 (회수돼도 집히지 않을 것이므로)
        - `running` 은 `open_count()` 와 같은 수. 화면 한 번에 다 보이려고 여기서도 센다
        """
        row = self._conn.execute(
            f"""
            SELECT
              count(*) FILTER (WHERE {_CLAIMABLE}) AS waiting,
              count(*) FILTER (WHERE r.status = %(status)s AND NOT {_HELD}
                                 AND r.requested_at IS NOT NULL
                                 AND r.requested_at >= now() - make_interval(mins => %(stale)s))
                  AS claimed,
              count(*) FILTER (WHERE r.status = %(status)s AND {_HELD}) AS held,
              count(*) FILTER (WHERE r.status = %(running)s) AS running,
              count(*) FILTER (WHERE r.status = %(failed)s
                                 AND r.completed_at >= now() - interval '1 hour') AS failed_1h
              FROM ardp.orc_run r
             WHERE r.module_id = %(module_id)s
            """,
            {
                "module_id": module_id,
                "status": RunStatus.REQUESTED.value,
                "running": RunStatus.RUNNING.value,
                "failed": RunStatus.FAILED.value,
                "stale": stale_minutes,
            },
        ).fetchone()
        return {k: int(row[k]) for k in ("waiting", "claimed", "held", "running", "failed_1h")}

    def queue_next(
        self, module_id: int, *, stale_minutes: int, limit: int = 5
    ) -> list[dict[str, Any]]:
        """그 모듈에서 «지금 순서대로» 집힐 Job — 우선순위가 보이는 자리.

        정렬은 `claim()` 과 같다 (`priority DESC, 가장 이른 created_at`). Job 당 한 줄.
        """
        rows = self._conn.execute(
            f"""
            SELECT j.job_id, j.title, j.priority, count(*) AS waiting
              FROM ardp.orc_run r
              JOIN ardp.orc_job j USING (job_id)
             WHERE r.module_id = %(module_id)s AND {_CLAIMABLE}
             GROUP BY j.job_id, j.title, j.priority
             ORDER BY j.priority DESC, min(r.created_at)
             LIMIT %(limit)s
            """,
            {
                "module_id": module_id,
                "status": RunStatus.REQUESTED.value,
                "stale": stale_minutes,
                "limit": limit,
            },
        ).fetchall()
        return [
            {
                "job_id": int(r["job_id"]),
                "title": r["title"],
                "priority": int(r["priority"]),
                "waiting": int(r["waiting"]),
            }
            for r in rows
        ]

    def resume_job(self, job_id: int) -> bool:
        """닫힌 Job(`FAILED` · `DONE`)을 다시 `RUNNING` 으로. 재개한 run 이 있을 때만 부른다.

        안 열면 재개한 run 이 끝나도 `settle_job` 이 0행이라 Job 이 옛 상태로 남는다.
        `DRAFT` · `CANCELED` 는 안 건드린다 — 시작은 사용자가, 취소는 되돌리지 않는다.
        """
        row = self._conn.execute(
            "UPDATE ardp.orc_job SET status = %(running)s, status_msg = NULL,"
            " status_changed_at = now()"
            " WHERE job_id = %(job_id)s AND status = ANY(%(closed)s) RETURNING job_id",
            {
                "running": JobStatus.RUNNING.value,
                "job_id": job_id,
                "closed": [JobStatus.FAILED.value, JobStatus.DONE.value],
            },
        ).fetchone()
        return row is not None

    # ── ⑪ 범위 재수행 · standby · 검수 (ddl/019, docs/design/0008 §3) ──────
    #
    # 새 run 을 만들지 않는다 — 같은 run_id 에 attempt_seq 만 올린 시도를 연다. 산출물 자리가
    # run_id 로 정해지므로 같은 자리에 덮어써진다. 커밋은 호출자 담당.

    def start_rerun(self, job_id: int, *, to_stage: str) -> datetime | None:
        """닫힌 Job 이나 검수 대기 Job 을 범위 재수행으로 다시 연다. 시작 시각을 돌려준다.

        `rerun_started_at` 은 «지금»이다 — 이보다 먼저 만든 시도는 지난 결과라 다시 연다.
        실행 중이거나 등록만 된 Job 이면 0행 → `None`.
        """
        row = self._conn.execute(
            """
            UPDATE ardp.orc_job
               SET status = %(running)s, status_msg = NULL, status_changed_at = now(),
                   rerun_to_stage = %(to)s, rerun_started_at = clock_timestamp()
             WHERE job_id = %(job_id)s AND status = ANY(%(restartable)s)
         RETURNING rerun_started_at
            """,
            {
                "running": JobStatus.RUNNING.value,
                "to": to_stage,
                "job_id": job_id,
                "restartable": [
                    JobStatus.FAILED.value,
                    JobStatus.DONE.value,
                    JobStatus.STANDBY.value,
                ],
            },
        ).fetchone()
        return row["rerun_started_at"] if row else None

    def clear_rerun_to_stage(self, job_id: int) -> None:
        """범위 재수행의 끝 칸 해제.

        `rerun_started_at` 은 유지. 지우면 승인 뒤 칸의 지난 결과에 새 시도를 열 수 없기 때문.
        """
        self._conn.execute(
            "UPDATE ardp.orc_job SET rerun_to_stage = NULL WHERE job_id = %s", (job_id,)
        )

    def set_standby_stage(self, job_id: int, stage_id: str, *, on: bool) -> tuple[str, ...]:
        """칸의 standby 를 켜거나 끈다. 바뀐 뒤의 칸 목록을 돌려준다. 두 번 켜도 한 번이다."""
        row = self._conn.execute(
            """
            UPDATE ardp.orc_job
               SET standby_stages = CASE WHEN %(on)s
                                         THEN array_append(array_remove(standby_stages, %(stage)s),
                                                           %(stage)s)
                                         ELSE array_remove(standby_stages, %(stage)s) END
             WHERE job_id = %(job_id)s
         RETURNING standby_stages
            """,
            {"on": on, "stage": stage_id, "job_id": job_id},
        ).fetchone()
        return tuple(row["standby_stages"] or ()) if row else ()

    def set_review_stage(self, job_id: int, stage_id: str, *, on: bool) -> tuple[str, ...]:
        """칸의 검토를 켜거나 끈다 (ddl/023). 바뀐 뒤의 칸 목록 반환. 두 번 켜도 한 번."""
        row = self._conn.execute(
            """
            UPDATE ardp.orc_job
               SET review_stages = CASE WHEN %(on)s
                                        THEN array_append(array_remove(review_stages, %(stage)s),
                                                          %(stage)s)
                                        ELSE array_remove(review_stages, %(stage)s) END
             WHERE job_id = %(job_id)s
         RETURNING review_stages
            """,
            {"on": on, "stage": stage_id, "job_id": job_id},
        ).fetchone()
        return tuple(row["review_stages"] or ()) if row else ()

    def reopen_for_rerun(
        self,
        run: Run,
        *,
        status: RunStatus,
        retry_budget: int,
        reopened_by: str | None = None,
    ) -> Run | None:
        """닫힌 run 에 새 시도(`attempt_seq + 1`)를 연다 — 범위 재수행의 «덮어쓰기».

        - `run` 은 최신 시도다. terminal 이 아니면 아무것도 안 한다(`None`) — 열린 시도는 하나다
        - `retry_limit = 새 시도 + 예산 − 1` — 재수행 때문에 재시도 횟수가 줄지 않는다
          (`retry_failed` 와 같은 방식. 시도 번호는 언제나 올라간다)
        - **입력 간선은 복사하지 않는다.** 앞 단계도 새로 돌았을 수 있어 부모 시도가 다르다 —
          호출자가 «지금의» 부모로 `link_inputs` 한다
        - `status` 는 `REQUESTED`(큐) 또는 `STANDBY`(검수 대기)
        """
        if run.status not in RUN_TERMINAL:
            return None
        seq = run.attempt_seq + 1
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                                  run_type, status, input_uri, input_name, job_connection_id,
                                  retry_limit, reopened_by, doc_id)
                 VALUES (%(run_id)s, %(seq)s, %(job_id)s, %(module_id)s,
                         %(run_type)s, %(status)s, %(input_uri)s, %(input_name)s,
                         %(job_connection_id)s, %(retry_limit)s, %(reopened_by)s, %(doc_id)s)
            ON CONFLICT DO NOTHING
              RETURNING run_id
            """,
            {
                "run_id": run.run_id,
                "seq": seq,
                "job_id": run.job_id,
                "module_id": run.module_id,
                "run_type": run.run_type,
                "status": status.value,
                "input_uri": run.input_uri,
                "input_name": run.input_name,
                "job_connection_id": run.job_connection_id,
                "retry_limit": seq + retry_budget - 1,
                "reopened_by": reopened_by,
                "doc_id": run.doc_id,
            },
        ).fetchone()
        return self.run(run.run_id) if row is not None else None

    def insert_closed(
        self,
        *,
        run_id: str,
        job_id: int,
        module_id: int,
        run_type: str,
        input_uri: str,
        status: RunStatus,
        status_msg: str,
        previous: Run | None,
        output_uri: str | None = None,
        job_connection_id: int | None = None,
        doc_id: str | None = None,
    ) -> Run | None:
        """컴포넌트를 부르지 않고 «이미 끝난» 시도 행을 넣는다 — 패스(`COMPLETED`) 와
        패스할 결과가 없을 때(`FAILED`)가 쓴다.

        `previous` 가 있으면 그 run 의 다음 시도로, 없으면 첫 시도로 넣는다. 열린 시도가
        있으면 넣지 않는다(`None`) — 열린 시도는 run 당 하나다.
        """
        if status not in RUN_TERMINAL:
            raise ValueError(f"{run_id}: 끝난 시도만 넣는다 — {status}")
        if previous is not None and previous.status not in RUN_TERMINAL:
            return None
        seq = previous.attempt_seq + 1 if previous is not None else 1
        row = self._conn.execute(
            """
            INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id, run_type, status,
                                  input_uri, input_name, output_uri, status_msg, completed_at,
                                  job_connection_id, doc_id)
                 VALUES (%(run_id)s, %(seq)s, %(job_id)s, %(module_id)s, %(run_type)s,
                         %(status)s, %(input_uri)s, %(input_name)s, %(output_uri)s, %(msg)s,
                         now(), %(job_connection_id)s, %(doc_id)s)
            ON CONFLICT DO NOTHING
              RETURNING run_id
            """,
            {
                "run_id": run_id,
                "seq": seq,
                "job_id": job_id,
                "module_id": module_id,
                "run_type": run_type,
                "status": status.value,
                "input_uri": input_uri,
                "input_name": previous.input_name if previous is not None else None,
                "output_uri": output_uri,
                "msg": status_msg[:4000],
                "job_connection_id": job_connection_id,
                "doc_id": doc_id,
            },
        ).fetchone()
        return self.run(run_id) if row is not None else None

    def pass_requested(self, run: Run, adopt: Run) -> Run | None:
        """대기열의 시도(`REQUESTED`)를 패스로 닫는다 — 실행 중에 pass 칸 standby 를 켰을 때."""
        row = self._conn.execute(
            """
            UPDATE ardp.orc_run
               SET status = %(completed)s, output_uri = %(output_uri)s, status_msg = %(msg)s,
                   completed_at = now(), requested_at = NULL
             WHERE run_id = %(run_id)s AND attempt_seq = %(seq)s AND status = %(requested)s
         RETURNING run_id
            """,
            {
                "completed": RunStatus.COMPLETED.value,
                "output_uri": adopt.output_uri,
                "msg": passed_msg(adopt),
                "run_id": run.run_id,
                "seq": run.attempt_seq,
                "requested": RunStatus.REQUESTED.value,
            },
        ).fetchone()
        return self.run(run.run_id) if row is not None else None

    def latest_success_by_doc(self, job_id: int, module_id: int) -> dict[str, Run]:
        """그 단계에서 문서(`doc_id`)마다 «가장 최근에 성공한» 시도 — 패스가 채택할 결과.

        run 이 아니라 문서로 묶는다. 앞 단계를 다시 돌려 `output_uri` 가 바뀌면 자식의
        `run_id` 도 바뀌어 run_id 로는 지난 결과를 못 찾는다.
        """
        rows = self._conn.execute(
            _RUN_VIEW
            + """
             WHERE r.job_id = %(job_id)s AND r.module_id = %(module_id)s
               AND r.status = %(completed)s AND r.doc_id IS NOT NULL
               AND r.output_uri IS NOT NULL
             ORDER BY r.doc_id, r.completed_at DESC NULLS LAST, r.attempt_seq DESC
            """,
            {"job_id": job_id, "module_id": module_id, "completed": RunStatus.COMPLETED.value},
        ).fetchall()
        out: dict[str, Run] = {}
        for row in rows:
            run = to_run(row)
            if run.doc_id is not None:
                out.setdefault(run.doc_id, run)
        return out

    def runs_in_status(
        self, job_id: int, module_ids: Sequence[int], status: RunStatus
    ) -> list[Run]:
        """그 Job 의 그 모듈들에서 지금 `status` 인 시도들 — 실행 중 모드 변경의 재료."""
        if not module_ids:
            return []
        rows = self._conn.execute(
            _RUN_VIEW + " WHERE r.job_id = %(job_id)s AND r.module_id = ANY(%(modules)s)"
            " AND r.status = %(status)s ORDER BY r.created_at, r.run_id",
            {"job_id": job_id, "modules": list(module_ids), "status": status.value},
        ).fetchall()
        return [to_run(r) for r in rows]

    def move_runs(
        self,
        job_id: int,
        module_ids: Sequence[int],
        *,
        source: RunStatus,
        target: RunStatus,
        status_msg: str | None = None,
        run_ids: Sequence[str] | None = None,
    ) -> int:
        """그 모듈들의 `source` 시도를 `target` 으로. 옮긴 수.

        `run_ids` 를 주면 그 run 들만 옮긴다 — 문서를 골라 승인할 때 (ddl/023).

        쓰는 짝은 셋이다 — `REQUESTED → STANDBY`(검수 대기로 뺌) · `STANDBY → REQUESTED`(승인) ·
        `STANDBY → ABORTED`(반려). 선점 표시(`requested_at`)는 지운다 — 큐에 다시 들어가면
        처음부터 집혀야 한다.
        """
        if not module_ids:
            return 0
        cursor = self._conn.execute(
            """
            UPDATE ardp.orc_run
               SET status = %(target)s, requested_at = NULL,
                   status_msg = COALESCE(%(msg)s, status_msg),
                   completed_at = CASE WHEN %(target)s = ANY(%(terminal)s) THEN now()
                                       ELSE completed_at END
             WHERE job_id = %(job_id)s AND module_id = ANY(%(modules)s) AND status = %(source)s
               AND (%(run_ids)s::uuid[] IS NULL OR run_id = ANY(%(run_ids)s::uuid[]))
            """,
            {
                "run_ids": list(run_ids) if run_ids is not None else None,
                "target": target.value,
                "source": source.value,
                "msg": status_msg,
                "terminal": [s.value for s in RUN_TERMINAL],
                "job_id": job_id,
                "modules": list(module_ids),
            },
        )
        return cursor.rowcount

    def abort_open_runs(self, job_id: int, *, reason: str, run_id: str | None = None) -> int:
        """Job 의 열린 시도(대기열 · 검수 대기 · 보낸 것)를 전부 `ABORTED` 로. 접은 수 (021).

        보낸 것(`RUNNING`)만 `aborted_at` 을 찍는다 — 컴포넌트가 아직 처리 중일 수 있어
        in-flight 로 계속 세고, 늦은 콜백이 오면 지운다. 컴포넌트에는 아무것도 보내지 않는다.

        `run_id` 를 주면 그 run 하나만 접는다 — 같은 규칙이라 SQL 을 한 벌 더 두지 않는다.
        """
        cursor = self._conn.execute(
            """
            UPDATE ardp.orc_run
               SET status = %(aborted)s, status_msg = %(reason)s, completed_at = now(),
                   aborted_at = CASE WHEN status = %(running)s THEN now() END,
                   requested_at = CASE WHEN status = %(running)s THEN requested_at END
             WHERE job_id = %(job_id)s AND status = ANY(%(open)s)
               AND (%(run_id)s::uuid IS NULL OR run_id = %(run_id)s::uuid)
            """,
            {
                "aborted": RunStatus.ABORTED.value,
                "reason": reason[:4000],
                "running": RunStatus.RUNNING.value,
                "job_id": job_id,
                "run_id": run_id,
                "open": [
                    RunStatus.REQUESTED.value,
                    RunStatus.STANDBY.value,
                    RunStatus.RUNNING.value,
                ],
            },
        )
        return cursor.rowcount

    def abort_in_flight(self, run: Run, *, zombie_minutes: int) -> bool:
        """그 시도는 접었지만 컴포넌트가 아직 처리 중일 수 있나 — `open_count_in` 과 같은 판정.

        보낸 뒤 접은 시도(`aborted_at`)가 실행 타임아웃 안이면 참이다. 늦은 콜백이 오면
        `aborted_at` 이 지워져 거짓이 된다. 참인 동안 새 시도를 열면 옛 시도와 새 시도가
        같은 산출물 자리에 함께 쓴다.
        """
        row = self._conn.execute(
            """
            SELECT 1 FROM ardp.orc_run
             WHERE run_id = %(run_id)s::uuid AND attempt_seq = %(seq)s
               AND status = %(aborted)s
               AND aborted_at > now() - make_interval(mins => %(zombie)s)
            """,
            {
                "run_id": run.run_id,
                "seq": run.attempt_seq,
                "aborted": RunStatus.ABORTED.value,
                "zombie": zombie_minutes,
            },
        ).fetchone()
        return row is not None

    def late_callback_for_abort(self, run_id: str, attempt_seq: int | None) -> datetime | None:
        """취소로 접은 시도에 콜백이 늦게 왔다 — `aborted_at` 을 지우고 그 시각을 돌려준다.

        좀비 셈이 끝난다(컴포넌트가 일을 마쳤다). 그 시도가 run 의 «최신» 시도일 때만이다 —
        그 뒤에 새 시도가 열렸으면 폴더는 새 시도의 것이라 손대지 않는다(`None`).
        """
        row = self._conn.execute(
            """
            WITH latest AS (
                SELECT run_id, max(attempt_seq) AS seq FROM ardp.orc_run
                 WHERE run_id = %(run_id)s GROUP BY run_id
            ), cleared AS (
                SELECT r.run_id, r.attempt_seq, r.aborted_at FROM ardp.orc_run r
                  JOIN latest l ON l.run_id = r.run_id AND l.seq = r.attempt_seq
                 WHERE r.status = %(aborted)s AND r.aborted_at IS NOT NULL
                   AND (%(seq)s::integer IS NULL OR r.attempt_seq = %(seq)s)
            )
            UPDATE ardp.orc_run r SET aborted_at = NULL
              FROM cleared c
             WHERE r.run_id = c.run_id AND r.attempt_seq = c.attempt_seq
         RETURNING c.aborted_at
            """,
            {"run_id": run_id, "seq": attempt_seq, "aborted": RunStatus.ABORTED.value},
        ).fetchone()
        return row["aborted_at"] if row else None

    def wake_job(self, job_id: int) -> bool:
        """검수 대기 Job(`STANDBY`)을 `RUNNING` 으로 — 승인해서 큐에 run 이 들어갔을 때."""
        row = self._conn.execute(
            "UPDATE ardp.orc_job SET status = %s, status_changed_at = now()"
            " WHERE job_id = %s AND status = %s RETURNING job_id",
            (JobStatus.RUNNING.value, job_id, JobStatus.STANDBY.value),
        ).fetchone()
        return row is not None

    def not_requested(self, runs: Sequence[Run]) -> set[str]:
        """선점한 시도 중 «지금은» `REQUESTED` 가 아닌 것 — 전송 직전 확인용 (`_sender`).

        선점과 전송 사이에 검수 대기 · 패스로 바뀐 건은 보내지 않는다. 시도 단위로 본다 —
        같은 run 의 옛 시도는 terminal 이라 run 단위로 보면 전부 걸린다.
        """
        if not runs:
            return set()
        rows = self._conn.execute(
            """
            SELECT r.run_id::text AS run_id
              FROM ardp.orc_run r
              JOIN unnest(%(ids)s::uuid[], %(seqs)s::int[]) AS t(run_id, attempt_seq)
                ON t.run_id = r.run_id AND t.attempt_seq = r.attempt_seq
             WHERE r.status <> %(requested)s
            """,
            {
                "ids": [r.run_id for r in runs],
                "seqs": [r.attempt_seq for r in runs],
                "requested": RunStatus.REQUESTED.value,
            },
        ).fetchall()
        return {str(r["run_id"]) for r in rows}

    # ── ⑨ 에셋 층의 재료 — 「무엇이 새로 끝났나」 ───────────────────

    def jobs_started_since(self, since: Any, *, limit: int) -> list[tuple[int, Any]]:
        """`DRAFT` 를 떠난 Job — `(job_id, status_changed_at)`. 파티션 등록의 재료.

        `since` 이후에 상태가 바뀐 것만 본다. 실패·완료로 바뀐 것도 포함된다 —
        파티션은 한 번 있으면 되고 두 번 등록해도 해가 없다.
        """
        rows = self._conn.execute(
            """
            SELECT job_id, status_changed_at FROM ardp.orc_job
             WHERE status <> %(draft)s
               AND (%(since)s::timestamptz IS NULL OR status_changed_at >= %(since)s)
             ORDER BY status_changed_at, job_id
             LIMIT %(limit)s
            """,
            {"draft": JobStatus.DRAFT.value, "since": since, "limit": limit},
        ).fetchall()
        return [(int(r["job_id"]), r["status_changed_at"]) for r in rows]

    def stages_completed_since(self, since: Any, *, limit: int) -> list[dict[str, Any]]:
        """`since` 이후에 «단계 전체»가 성공으로 끝난 `(job, 단계)` — 에셋화의 재료.

        단계가 끝났다 = 그 Job 의 그 단계 run 전부의 «최신 시도»가 `COMPLETED`.
        `since` 이후(같은 시각 포함 — 한 주기의 상한에 잘린 동시각 단계를 다음 주기가
        다시 보게)에 끝난 시도가 하나라도 있는 단계만 후보로 잡고(부분 인덱스
        `orc_run_completed_idx`), 후보마다 전부 성공인지를 센다. 재개로 다시 끝난
        단계도 여기 다시 나온다 — 그것이 맞다. 에셋은 최신 실체화를 보여 준다.

        반환 행: `job_id` · `module_id` · `component_nm` · `module_nm` · `runs`(수) ·
        `output_uris`(성공 시도의 산출물, 생성 순) · `versions` · `done_at`(마지막 완료 시각) ·
        `attempts`(성공한 시도 — `(run_id, attempt_seq, component_version)`, run_id 순.
        에셋 층이 이것으로 결과 집합의 «지문»(data version)을 만든다).
        """
        rows = self._conn.execute(
            f"""
            WITH recent AS (
                SELECT DISTINCT job_id, module_id FROM ardp.orc_run
                 WHERE status = %(completed)s
                   AND (%(since)s::timestamptz IS NULL OR completed_at >= %(since)s)
            ),
            latest AS (
                SELECT t.* FROM ({_LATEST}
                  JOIN recent x ON x.job_id = r.job_id AND x.module_id = r.module_id
                 ORDER BY r.run_id, r.attempt_seq DESC) t
            )
            SELECT job_id, module_id, component_nm, module_nm,
                   count(*) AS runs,
                   array_agg(output_uri ORDER BY created_at) AS output_uris,
                   array_agg(DISTINCT component_version) AS versions,
                   json_agg(json_build_array(run_id::text, attempt_seq, component_version)
                            ORDER BY run_id) AS attempts,
                   max(completed_at) AS done_at
              FROM latest
             GROUP BY job_id, module_id, component_nm, module_nm
            HAVING bool_and(status = %(completed)s)
             ORDER BY done_at, job_id, module_id
             LIMIT %(limit)s
            """,
            {"completed": RunStatus.COMPLETED.value, "since": since, "limit": limit},
        ).fetchall()
        return [
            {
                "job_id": int(r["job_id"]),
                "module_id": int(r["module_id"]),
                "component_nm": r["component_nm"],
                "module_nm": r["module_nm"],
                "runs": int(r["runs"]),
                "output_uris": [u for u in (r["output_uris"] or []) if u],
                "versions": [v for v in (r["versions"] or []) if v],
                "attempts": [(a[0], int(a[1]), a[2]) for a in (r["attempts"] or [])],
                "done_at": r["done_at"],
            }
            for r in rows
        ]

    def commit(self) -> None:
        self._conn.commit()

    def rollback(self) -> None:
        self._conn.rollback()


__all__ = [
    "RUN_FIELDS",
    "to_hold",
    "ConnectionSettings",
    "JobProgress",
    "ModuleRef",
    "ScanRef",
    "SchemaMissing",
    "Transitions",
    "connect",
    "to_edge",
    "to_job",
    "to_job_connection",
    "to_run",
]
