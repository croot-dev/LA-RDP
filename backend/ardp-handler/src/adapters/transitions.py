"""`ardp.orc_run` 상태 기계. run 의 선점과 상태 전이를 수행하는 유일한 모듈.

오케스트레이터 소유 테이블(`ardp.orc_*`)의 읽기 · 쓰기도 여기 모임. 상태를 갖는 축은
`orc_run` 하나이며 그 행이 곧 실행 이력임.

재시도는 새 행으로 기록 (PK = `(run_id, attempt_seq)`).

- `fail()` 은 현재 시도를 닫고, 재시도 한계 안이면 다음 시도 행을 INSERT. 그 행이
  재제출 대기열이라 재제출 코드가 따로 없음
- run 사이의 계보는 `orc_run_edge` (`schema/ddl/007`). 다음 run 을 INSERT 하는
  트랜잭션에서 `link_inputs()` 가 함께 기록하고, 자식이 재시도되면 새 시도로 복사
- run 당 열린 시도는 최대 하나. 부분 유니크 인덱스 `orc_run_one_open_attempt_idx` 가 보장
- 전이(`mark_running` · `release` · `fail` · `settle`)에 `attempt_seq` 를 주면 그 시도만 변경.
  시도 1 의 늦은 콜백이 시도 2 를 닫지 못하게 하기 위함

연결은 스레드 간 공유 불가. 연결 하나가 트랜잭션 하나를 직렬로 처리하므로 DB 쓰기는
연결을 연 스레드에서만 수행.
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
    """진행 상태 DB 접속 정보. 출처는 루트 `.env` 하나 (CLAUDE.md 규칙 1).

    기본값 없음. 계정 · 호스트 · DB 이름이 코드에 들어가면 `.env` 한 줄로 교체할 수
    없기 때문.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    pg_dsn: str


#: `ardp.orc_run` 에서 읽는 컬럼. 테이블이 곧 이력이라 전 컬럼을 읽음.
#:
#: - 단계 신원은 `(component_nm, module_nm)` 짝이며 단계 표(`stages/table.py`)가 관리
#: - `callback_token` 컬럼 없음. 저장하지 않고 검증 시 재계산 (`identity.callback_token`)
#: - 시도 카운터 컬럼 없음. 시도가 곧 행이고 `attempt_seq` 가 순번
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
    # 등록 시점에 고정한 접속 정보 사본의 ID. 커넥터 · 목적지 단계만 값이 있음.
    "job_connection_id",
    "created_at",
    "requested_at",
    "completed_at",
    # ddl/007 · 011: 이 시도를 처리한 버전 · 백필이 지정한 재시도 한계 · 이 시도를 연 엔진 실행.
    "component_version",
    "retry_limit",
    "backfill_engine_run_id",
    # ddl/010: 이 시도를 전송한 엔진 실행. `claim()` 이 기록.
    "dispatch_engine_run_id",
    # ddl/012: 재실행 API 로 이 시도를 연 요청자.
    "reopened_by",
    # ddl/017: 이 run 이 다루는 문서(수집 run_id). 1-file 단계만 값이 있음.
    "doc_id",
    # ddl/020: 이 시각 전에는 선점하지 않음 (백오프).
    "not_before",
)

_RUN_COLUMNS = ", ".join(f'r."{name}"' for name in RUN_FIELDS)

#: 선점 가능 조건의 유일한 정의 (`docs/design/0003` §5.1).
#: `claim()` · `pending()` · `queue_counts()` · `queue_next()` 가 공유. 갈라지면 화면의
#: `waiting` 수와 실제 선점 수가 어긋나고, 실행해 보기 전에는 드러나지 않기 때문.
#: 별칭 `r` = `orc_run`. 파라미터 `status` · `stale` 는 호출자가 지정.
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

#: 보류 여부만 보는 조건. `queue_counts()` 의 `held` 와 `held_run_ids()`(전송 직전 확인)가 사용.
_HELD = """
    EXISTS (SELECT 1 FROM ardp.orc_job_hold h
             WHERE h.job_id = r.job_id
               AND (h.module_id IS NULL OR h.module_id = r.module_id))
"""


def _info_number(*path: str) -> str:
    """`l.info` 의 `path` 위치 값이 수일 때만 numeric 으로 꺼내는 SQL 조각. 아니면 `NULL`.

    `path` 는 SQL 에 그대로 이어 붙이므로 코드 상수만 전달. 외부 입력 전달 금지.
    """
    at = "{" + ",".join(path) + "}"
    return (
        f"CASE WHEN jsonb_typeof(l.info #> '{at}') = 'number' THEN (l.info #>> '{at}')::numeric END"
    )


def _info_items(kind: str) -> str:
    """의미 분석 콜백 `chunks[].items[]` 중 `type == kind` 인 항목 수를 세는 SQL 조각.

    `chunks` 가 배열이 아니면 `NULL`. `kind` 는 SQL 에 그대로 이어 붙이므로 코드 상수만 전달.
    """
    return (
        "CASE WHEN jsonb_typeof(l.info -> 'chunks') = 'array' THEN jsonb_array_length("
        f"jsonb_path_query_array(l.info, '$.chunks[*].items[*] ? (@.type == \"{kind}\")'))"
        " END"
    )


#: `orc_run_edge` 조회의 공통 SELECT. 간선 컬럼을 바꾸면 여기만 수정.
_EDGE_COLUMNS = """
    SELECT job_id, parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq, input_uri
      FROM ardp.orc_run_edge
"""

#: 컴포넌트 · 모듈 이름을 붙인 run 조회. run 은 `module_id` 만 가지므로
#: `component_id` · `component_nm` · `module_nm` 은 조인으로 획득.
_RUN_VIEW = f"""
    SELECT {_RUN_COLUMNS}, c.component_id, c.component_nm, m.module_nm
      FROM ardp.orc_run r
      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
      JOIN ardp.orc_component c ON c.component_id = m.component_id
"""

#: run_id 별 최신 시도 행. `ORDER BY r.run_id, r.attempt_seq DESC` 와 함께 사용.
_LATEST = f"""
    SELECT DISTINCT ON (r.run_id)
           {_RUN_COLUMNS}, c.component_id, c.component_nm, m.module_nm
      FROM ardp.orc_run r
      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
      JOIN ardp.orc_component c ON c.component_id = m.component_id
"""


@dataclass(frozen=True, slots=True)
class ModuleRef:
    """카탈로그 한 행. 컴포넌트와 그 모듈의 짝."""

    module_id: int
    module_nm: str
    component_id: int
    component_nm: str


@dataclass(frozen=True, slots=True)
class ScanRef:
    """커넥터 `ardp.con_scans` 행 중 Job 등록이 읽는 컬럼.

    커넥터 소유 테이블이라 필요한 컬럼만 조회. 나머지 컬럼은 커넥터가 바꿔도 영향 없음.
    """

    scan_id: int
    status: str
    #: 스캔 대상 커넥션. Job 접속 정보 사본의 원본.
    connection_id: int
    #: 커넥션 방향. `source` 가 아니면 등록 거절. 적재용 커넥션을 수집 대상으로 쓰는 것을 방지.
    connection_direction_type: str
    #: 선택된 항목 수. 0 이면 등록 거절. 대상 없는 Job 은 불필요하기 때문.
    selected_count: int


@dataclass(frozen=True, slots=True)
class ConnectionRef:
    """커넥터 `ardp.con_connections` 행 중 목적지 검사가 읽는 컬럼.

    `ScanRef` 와 같은 이유로 필요한 컬럼만 조회.
    """

    connection_id: int
    name: str
    connection_type: str
    direction_type: str


@dataclass(frozen=True, slots=True)
class JobProgress:
    """Job 하나의 진행 현황. SQL 결과를 그대로 담고 파이썬 계산은 없음.

    `stages` 원소는 `id` · `status` · `percent` · `counts`. 목록 응답은 `counts` 와
    `percent` 를 제외하고(`api._brief`) 상세 응답은 전부 포함. 목록 카드는 단계 이름과
    상태만 그리고, 상태별 run 수는 펼쳤을 때만 쓰기 때문.

    파이썬에서 다시 집계하지 않음. 집계 규칙이 두 곳에 생기면 어느 쪽이 화면에
    나가는지 알 수 없기 때문.
    """

    file_count: int
    percent: int
    current_stage: str | None
    failed_files: int
    stages: list[dict[str, Any]]


#: `orc_job_connection` 조회의 공통 SELECT. 컬럼을 늘리면 여기만 수정.
_JOB_CONNECTION_COLUMNS = """
    SELECT job_connection_id, job_id, direction_type, origin_connection_id,
           connection_nm, connection_type, config, secret
      FROM ardp.orc_job_connection
"""


class SchemaMissing(RuntimeError):
    """`ardp` 스키마 없음. 빈 결과 대신 이 예외로 실패를 드러냄."""


@contextmanager
def connect(dsn: str) -> Iterator[psycopg.Connection]:
    """단계 런 1회용 DB 연결. `autocommit=False` 이며 블록을 벗어나면 닫음."""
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
    """DB 행을 `Run` 으로 변환.

    - 모르는 `status` 는 `ValueError`. 오케스트레이터 소유 테이블이라 마이그레이션 사고이기 때문
    - `run_type` 은 문자열 그대로 유지. `ardp.orc_run_type` 에 값이 계속 추가되기 때문
    - 조인 없이 읽은 행은 이름 필드가 빈 값. 채우는 것은 호출자 담당 (`claim` 참고)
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
    """패스한 시도의 `status_msg`. 채택한 시도를 `run_id#attempt_seq` 로 기록."""
    return f"{PASSED_PREFIX} {adopt.run_id}#{adopt.attempt_seq}"


#: 패스 시도의 `status_msg` 접두어. 상태가 `COMPLETED` 라 패스 여부의 유일한 표시이며,
#: 화면도 이 접두어로 패스를 구분.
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
    """DB 행을 `JobConnection` 으로 변환. `config` 와 `secret` 은 해석하지 않고 그대로 전달."""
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
    """오케스트레이터 테이블 접근 계층. 연결은 소유하지 않으며 커밋은 호출자 담당."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    # ── ⓪ 카탈로그 ──────────────────────────────────────────────────

    def module(self, component_nm: str, module_nm: str) -> ModuleRef | None:
        """`(component_nm, module_nm)` 짝의 카탈로그 행. 없거나 비활성이면 `None`.

        이름 짝은 `stages/table.py` 의 `PIPELINE` 이 주고, `module_id` 는 여기서 조회.
        bigserial 이라 코드에 고정 불가.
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
        """카탈로그에 기록된 컴포넌트 최신 버전. 기록이 없으면 `None`."""
        row = self._conn.execute(
            "SELECT version FROM ardp.orc_component WHERE component_id = %s", (component_id,)
        ).fetchone()
        return row["version"] if row else None

    def note_component_version(self, component_id: int, version: str | None) -> None:
        """콜백 · health 가 알려 준 버전을 카탈로그에 갱신. 값이 같거나 비어 있으면 미갱신."""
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
        """1차 시도 행 INSERT. 이미 있으면 무시하고 `False` 반환.

        - `run_id` 가 결정론적이라 PK 가 곧 중복 방지. n-file 배리어에서 두 콜백이
          동시에 와도 1건으로 수렴
        - Job 생성은 `REGISTERED`(대상 목록), 다음 단계 연결은 `REQUESTED`
        - `doc_id` 는 1-file 단계만 지정하며 앞 run 의 값을 그대로 사용 (ddl/017)
        - 커밋하지 않음. 앞 run 을 닫는 트랜잭션과 같아야 하기 때문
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
                "job_connection_id": job_connection_id,
                "doc_id": doc_id,
            },
        ).fetchone()
        return row is not None

    def activate(self, job_id: int) -> int:
        """Job 의 `REGISTERED` run 을 `REQUESTED`(대기열)로 전환. 전환한 행 수 반환."""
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
        """전송할 run 선점. 이 메서드 안에서 커밋.

        - 선점 표시(`requested_at`)를 기록하고 즉시 커밋해 잠금을 짧게 유지. 처리 내내
          잠그면 VACUUM 이 dead tuple 을 회수하지 못하고, 중간 실패 시 앞의 선점도 롤백되기 때문
        - `dispatch_engine_run_id` 는 이번 선점을 수행하는 엔진 실행. run 과 엔진 실행을
          잇는 유일한 기록 (ddl/010)
        - `REQUESTED` + `requested_at` 이 선점 상태. `stale_minutes` 가 지나면 다시 선점되므로
          선점 조건이 회수를 겸함. 별도 정리 작업 불필요
        - 선점 뒤 부모 재실행이 커밋된 행은 `_refresh_claimed_inputs()` 로 입력 갱신 또는
          선점 해제
        """
        # 정책은 두 곳 (ddl/012). `_CLAIMABLE` 이 보류를 거르고 정렬이 우선순위를 반영.
        # `priority` 는 Job 컬럼이라 조인. run 에 복사하면 우선순위 변경 때 수천 행을 고쳐야 함.
        # `FOR UPDATE OF r` 로 run 행만 잠금.
        #
        # 같은 우선순위 안에서는 Job 별 라운드로빈 (ddl/020, `docs/design/0008` R3).
        # `created_at` 정렬만 쓰면 대형 Job 이 뒤에 온 소형 Job 을 막기 때문. Job 별 순번(`rn`)을
        # 매기고 우선순위 -> 순번 순으로 선점. 창 함수는 `FOR UPDATE` 와 같은 단계에 둘 수 없어
        # 순번은 잠그지 않는 CTE 에서, 잠금은 바깥에서 수행. Job 별 `LIMIT` 을 먼저 걸어
        # 전체 정렬을 회피.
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
        # 선점 질의의 스냅샷 이후 부모 재실행이 커밋됐을 수 있음. 다음 질의에서 다시 확인해
        # 완료된 새 부모 시도의 URI · 계보로 갱신. 선점 표시가 커밋된 뒤에는 재실행이 거절됨.
        ready = []
        for row in rows:
            if self._refresh_claimed_inputs(row):
                ready.append(row)
            else:
                self.release(str(row["run_id"]), attempt_seq=row["attempt_seq"])
        rows = ready
        self._conn.commit()
        # 배치 전체가 같은 모듈이라 이름은 조인 대신 `module` 에서 채움.
        runs = [to_run(r) for r in rows]
        for run in runs:
            run.component_id = module.component_id
            run.component_nm = module.component_nm
            run.module_nm = module.module_nm
        return runs

    def _refresh_claimed_inputs(self, run: dict[str, Any]) -> bool:
        """선점한 run 의 입력을 부모의 최신 성공 시도로 갱신. 전송 가능 여부 반환.

        부모 중 하나라도 최신 시도가 `COMPLETED` 가 아니거나 산출물이 없으면 `False`.
        호출자는 그 run 의 선점을 해제. 부모의 최신 시도가 간선과 다르면 간선을 교체하고,
        `input_uri` 가 옛 간선의 URI 와 같으면 새 산출물 URI 로 갱신.
        """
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
        """Job 의 모든 run 행 잠금. 재실행 검사 중 선점 · 콜백 반영을 차단.

        잠금은 트랜잭션 종료 시 풀리므로 호출자가 네트워크 I/O 전에 커밋 · 롤백해야 함.
        """
        self._conn.execute(
            "SELECT run_id FROM ardp.orc_run WHERE job_id = %s"
            " ORDER BY run_id, attempt_seq FOR UPDATE",
            (job_id,),
        ).fetchall()

    # ── ③ 전송 · 선점 해제 ──────────────────────────────────────────

    def mark_running(self, run_id: str, *, attempt_seq: int | None = None) -> None:
        """202 수신 후 `REQUESTED` 를 `RUNNING` 으로 전환.

        `requested_at` 을 다시 기록. `RUNNING` 에서는 전송 시각을 뜻하며, 타임아웃 스윕
        (`expired()`)이 이 시각으로 콜백 유실을 판정하기 때문.

        `attempt_seq` 를 주면 그 시도만 전환. 늦게 도착한 202 가 그 사이 열린 다음 시도를
        `RUNNING` 으로 만들지 못하게 하기 위함.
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
        """`REQUESTED` 행의 선점만 해제. 상태와 시도는 유지.

        `Transient` 실패가 여기로 옴. `delay_seconds` 를 주면 그 초만큼 `not_before` 를 미뤄
        재선점을 지연. 429 의 `Retry-After` 반영용 (`docs/design/0008` R2).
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
        """실패 1건 반영. 열린 시도를 `FAILED` 로 닫고, 한계 안이면 다음 시도 행 INSERT.

        - 반환값은 확정 여부(다음 시도 없음). `settle_job` 호출은 호출자가 결정
        - 대상은 4xx · 5xx · 실패 콜백 · 타임아웃. 연결 실패와 429 는 `Transient` 라
          `release()` 로 감
        - `permanent=True` 면 시도 순번과 무관하게 즉시 확정
        - 실패 사유는 시도별 행에 각각 남음
        - 이미 닫힌 시도에 대한 늦은 신호는 0행 갱신이라 결과를 덮지 않음
        - 한계는 행의 `retry_limit`, 없으면 `max_attempt`. 백필로 다시 연 run 은 자기 한계를 사용
        - 입력 간선을 새 시도로 복사. 재시도는 같은 부모의 같은 산출물을 다시 읽기 때문
        - 다음 시도는 `min(최대, 기본 x 2^(시도-1)) x 지터(0.5~1.5)` 초 뒤에 선점 가능 (ddl/020).
          `backoff_base_seconds` 가 0 이면 즉시 선점 가능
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
            return False  # 이미 닫힘. 늦은 신호는 결과를 덮지 않음

        max_attempt = row["retry_limit"] or max_attempt
        if permanent or row["attempt_seq"] >= max_attempt:
            return True

        # 부분 유니크 인덱스 `orc_run_one_open_attempt_idx` 가 열린 시도 중복을 차단.
        # 두 워커가 동시에 재시도 행을 만들어도 하나만 통과 (ON CONFLICT DO NOTHING).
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
                "input_name": row["input_name"],
                # 재시도 행도 접속 정보가 필요. 사본은 Job 수명 동안 불변이라 앞 시도 값을 복사.
                "job_connection_id": row["job_connection_id"],
                # 백필이 지정한 한계와 백필 실행 ID 도 승계.
                "retry_limit": row["retry_limit"],
                "backfill_engine_run_id": row["backfill_engine_run_id"],
                # 문서는 시도와 무관하게 동일. 간선에는 판 간선도 섞여 있어 간선에서 재계산하지
                # 않음 (ddl/017).
                "doc_id": row["doc_id"],
                "base": backoff_base_seconds,
                "max": backoff_max_seconds or backoff_base_seconds,
                "failed_seq": row["attempt_seq"],
            },
        )
        self.copy_input_edges(run_id, row["attempt_seq"], row["attempt_seq"] + 1)
        return False

    # ── ④ 완료 반영 · 콜백 ──────────────────────────────────────────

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
        """콜백 1건 반영. 커밋은 호출자 담당. 다음 단계 run 생성과 같은 트랜잭션이어야 하기 때문.

        | 반환값 | 뜻 | 콜백 응답 코드 |
        |---|---|---|
        | `"not_found"` | 모르는 run | 404 |
        | `"already"` | 이미 닫힌 run | 200. 4xx 면 컨테이너가 재시도하기 때문 |
        | `"completed"` | 완료 기록 | 200 |
        | `"failed"` | 실패 기록 (한계 안이면 새 시도 행) | 200 |

        `attempt_seq` 를 주면 그 시도가 열려 있을 때만 반영. 시도 1 이 타임아웃으로 닫히고
        시도 2 가 나간 뒤 시도 1 의 콜백이 늦게 오면 `"already"` 로 답하고 아무것도 바꾸지 않음.
        """
        row = self._conn.execute(
            _RUN_VIEW + " WHERE r.run_id = %(run_id)s AND r.status = ANY(%(active)s)"
            " AND (%(seq)s::integer IS NULL OR r.attempt_seq = %(seq)s)"
            " FOR UPDATE OF r",
            {"run_id": run_id, "active": [s.value for s in RUN_ACTIVE], "seq": attempt_seq},
        ).fetchone()
        if row is None:
            # 열린 시도 없음. 행이 있으면 이미 닫힌 run(`already`), 없으면 모르는 run.
            known = self._conn.execute(
                "SELECT 1 FROM ardp.orc_run WHERE run_id = %s LIMIT 1", (run_id,)
            ).fetchone()
            if known is None:
                return "not_found", None
            latest = self.run(run_id)
            return "already", latest

        run = to_run(row)
        self.note_component_version(run.component_id, component_version)
        # 카탈로그는 현재 버전 하나만 보관. 이 시도를 처리한 버전은 시도 행에 기록해
        # 과거 산출물을 만든 코드를 추적.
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
        """콜백 대기 시간이 한계를 넘은 `RUNNING` run 목록. 콜백 유실 회수의 유일한 수단.

        - 폴링이 없어 이 스윕이 없으면 콜백을 잃은 run 은 영구 정지
        - `REQUESTED` 는 대상 아님. 선점 만료로 회수되기 때문 (`_CLAIMABLE`)
        - `per_module` 은 `module_id` 별 한계(분) (`docs/design/0008` R4).
          없는 모듈은 `timeout_minutes`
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
        """한도 키를 공유하는 모듈들의 처리 중 run 합계 (`docs/design/0008` R1).

        `limit_for()` 는 컴포넌트 키(`dce` · `packager`)로 한도를 읽음. 그 키를 쓰는 모듈이
        둘이면 `RUNNING` 을 합산해야 함. 따로 세면 컨테이너에 한도의 두 배가 몰리기 때문.

        `zombie_minutes` 를 주면 그 시간 안에 취소된 run(`aborted_at`)도 포함 (ddl/021).
        취소 후에도 컴포넌트가 아직 처리 중일 수 있기 때문.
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
        """선점 가능하지만 `timeout_minutes` 동안 전송되지 못한 run 목록. `expired()` 의 짝.

        - `expired()` 는 전송 후 콜백이 없는 run, 이 메서드는 전송조차 못 한 run
        - 조건은 `_CLAIMABLE` 그대로. 보류 중인 행과 방금 선점된 행은 제외
        - 대기 기점은 대기열 진입 시각. 1단계 run 은 Job 생성 때 미리 등록돼 `created_at` 이
          이르므로 Job 상태 변경 시각(`status_changed_at`)과 비교해 늦은 쪽을 사용
        - 접근 불가 판정은 호출자가 health 로 수행. 여기서는 시간만 판정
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
        """run 의 최신 시도 행. 없으면 `None`."""
        row = self._conn.execute(
            _LATEST + " WHERE r.run_id = %s ORDER BY r.run_id, r.attempt_seq DESC",
            (run_id,),
        ).fetchone()
        return to_run(row) if row else None

    def attempts(self, run_id: str) -> list[Run]:
        """run 의 전체 시도 행. `attempt_seq` 오름차순."""
        rows = self._conn.execute(
            _RUN_VIEW + " WHERE r.run_id = %s ORDER BY r.attempt_seq", (run_id,)
        ).fetchall()
        return [to_run(r) for r in rows]

    def open_count(self, module_id: int) -> int:
        """모듈의 `RUNNING` run 수.

        컴포넌트가 이 오케스트레이터 전용일 때만 맞는 계산. 안전망은 컴포넌트의 429.
        """
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.orc_run WHERE module_id = %s AND status = %s",
            (module_id, RunStatus.RUNNING.value),
        ).fetchone()
        return int(row["n"])

    def pending(self, module_id: int, *, stale_minutes: int) -> bool:
        """모듈 대기열에 선점 가능한 run 존재 여부. 센서용.

        방금 선점된 행은 제외. 포함하면 센서가 빈 런을 띄우기 때문.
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
        """Job 의 한 단계에 대한 배리어 판정 직렬화. 트랜잭션 종료 시 자동 해제.

        형제 run 의 콜백이 서로 다른 연결로 동시에 오면 READ COMMITTED 에서는 서로의
        미커밋 `COMPLETED` 를 보지 못함. 모두 형제가 남았다고 판정해 아무도 배리어를
        열지 않는 문제가 실제 Postgres 에서 재현됨.

        행 잠금 대신 advisory lock 을 쓰는 이유는 교착 방지. 형제 행을 `FOR UPDATE` 로
        잡으면 각 콜백이 자기 행을 쥔 채 다른 행을 기다리기 때문.
        """
        self._conn.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
            (f"{job_id}:{module_id}",),
        )

    def open_in_stage(self, job_id: int, module_id: int) -> int:
        """Job 의 한 단계에서 열린 run 수. n-file 배리어 판정용.

        `lock_stage()` 호출 후에 세야 정확함. 그 전에는 다른 트랜잭션의 미커밋 전이를
        보지 못하기 때문.
        """
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.orc_run"
            " WHERE job_id = %s AND module_id = %s AND status = ANY(%s)",
            (job_id, module_id, [s.value for s in RUN_OPEN]),
        ).fetchone()
        return int(row["n"])

    def open_in_modules(self, job_id: int, module_ids: Sequence[int]) -> int:
        """Job 의 여러 단계에 걸친 열린 run 수. 배리어의 상류 판정용.

        직전 단계만 세면 더 앞 단계에서 보류 · 대기 중인 run 을 놓침. 그 run 들은 아직
        자식이 없어 직전 단계 0건이 전체 완료를 뜻하지 않기 때문. `open_in_stage` 와
        마찬가지로 `lock_stage()` 호출 후에 세야 정확함.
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
        """Job 의 한 단계에서 `COMPLETED` 인 시도 행 수. 0 이면 호출자가 배리어 대신 Job 을 닫음.

        `open_in_stage` 와 마찬가지로 `lock_stage()` 호출 후에 세야 정확함.
        """
        row = self._conn.execute(
            "SELECT count(*) AS n FROM ardp.orc_run"
            " WHERE job_id = %s AND module_id = %s AND status = %s",
            (job_id, module_id, RunStatus.COMPLETED.value),
        ).fetchone()
        return int(row["n"])

    def stage_output(self, job_id: int, module_id: int) -> str | None:
        """Job 의 한 단계에서 가장 최근에 완료된 시도의 `output_uri`. 없으면 `None`.

        `delivered_uri` · `package_artifact_uri` 계산에 사용.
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
        """Job 의 run 목록 (`OR-IF-005`). run 별 최신 시도 1행, `created_at` 순."""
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
        """`(component_nm, module_nm)` 별 상태별 run 수.

        진행은 저장하지 않고 조회 시점에 단계 표와 이 집계로 계산. run 상태는 최신
        시도 기준. 닫힌 옛 시도를 세면 재시도 하나가 run 두 개로 보이기 때문.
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
        """Job 별 화면 단계 칸의 진행 현황. 저장하지 않고 조회 시점에 계산.

        최신 시도 선별 · 모수 · 패키저 합산 · 퍼센트 · 단계 상태 계산을 SQL 한 문장에 모음.
        SQL 과 파이썬에 나누면 경계를 매번 다시 확인해야 하기 때문.
        규칙의 정본은 `docs/design/0002-job-list-and-detail-query.md` §5.

        주요 CTE:

        - `latest`: run 상태는 최신 시도 기준. 거르지 않으면 재시도한 run 이 여러 건으로 집계
        - `counted`: `CROSS JOIN stage_table` 로 run 이 없는 단계도 행으로 유지. 빠지면
          미착수 칸이 화면에서 사라지기 때문
        - `alive`: `dead_before` 는 앞 단계에서 실패 · 취소된 1-file 행의 누적합.
          n-file 실패는 파일 하나가 아니라 행 하나라 제외
        - `sized`: `total` 은 칸이 최종적으로 가질 수. 현재 행 수를 모수로 쓰면 run 이
          생길 때마다 모수가 늘어 퍼센트가 내려가기 때문
        - `cells`: 한 칸에 모듈이 둘인 단계(`package`)는 상태 수와 모수를 합산
        - `staged`: 단계 상태는 행에서 산출한 임시값. `ardp.orc_job_stage` 도입 시 이 절만 변경

        Args:
            job_ids: 조회할 Job. 빈 목록이면 질의 없이 `{}` 반환.

        Returns:
            `job_id` 별 `JobProgress`. 결과 행이 없는 `job_id` 는 키에 없음.
        """
        if not job_ids:
            # 빈 배열로 질의할 이유가 없어 생략.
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
        """Job 의 원천(`source`) 커넥션별 1단계 run 상태 집계.

        run 이 없는 커넥션도 0 으로 반환 (`LEFT JOIN`). 빠지면 화면에서 그 커넥션이 사라져
        등록 누락으로 오인되기 때문.

        `secret` 은 평문이라 반환하지 않음. `config` 는 해석하지 않고 그대로 반환.
        형식은 커넥션 유형별로 다르고 해석은 커넥터 담당이기 때문 (`ddl/003`).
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
        """화면 칸 하나의 산출물 한 페이지와 필터 적용 후 전체 건수.

        1행은 run 1건의 최신 시도. 시도 이력은 `GET /runs/{run_id}` 담당. 한 칸에 모듈이
        둘이면(`package`) 두 모듈의 run 이 섞여 나옴. 실패 · 취소 run 은 `output_uri` 가
        없어도 행을 반환. 산출물 부재도 정보이기 때문.

        상태 필터는 `DISTINCT ON` 이후(`hit` CTE)에 적용. `latest` 안에서 거르면 시도 1 이
        성공하고 시도 2 가 진행 중인 run(재발행 직후)이 완료로 잘못 보이기 때문.

        `size_bytes` 는 SQL 에서 읽지 않음. `status_msg` 가 JSON 이라는 보장이 없어
        캐스팅 실패 한 건이 조회 전체를 깨뜨리기 때문. 파이썬에서 읽음 (`api.size_of`).

        Args:
            job_id: 대상 Job.
            stage_id: 화면 칸 이름 (`stages/table.py` 의 `stage_id`).
            q: 입력 파일명 부분 일치. 빈 문자열이면 미적용.
            status: `orc_run.status` 값. 콤마로 여러 값 지정 (`COMPLETED,FAILED`).
                비어 있으면 전체 상태. 모르는 값은 0건. 오타로 500 을 내는 것보다
                나은 선택이기 때문.
            page: 1부터 시작하는 페이지 번호.
            size: 페이지당 건수.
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
        """Job 의 시작 시각과 종료 시각.

        시작 시각은 1단계 run 의 최초 `requested_at`. 종료 시각은 Job 이 닫힌 상태
        (`DONE` · `FAILED` · `CANCELED`)일 때만 `status_changed_at` 이고, 재실행으로 Job 이
        다시 열리면 `None`.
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
        """수집 run 한 페이지와 각 수집 run 에서 간선으로 도달한 run 의 최신 시도.

        반환 행은 (수집 run, 도달한 run) 쌍이며 수집 run 자신도 포함. 두 번째 값은
        검색 적용 후 수집 run 전체 건수. 페이지를 먼저 자른 뒤 그 수집 run 만 간선을
        따라가므로 비용이 Job 크기와 무관.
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
        """최신 시도가 `FAILED` 인 run 한 페이지와 필터 적용 후 전체 건수.

        파일명은 실패 run 에서 간선을 부모 방향으로 거슬러 만난 수집 run 의 이름.
        수집 run 이 여럿이면(n-file 단계) 하나를 고를 수 없어 빈 문자열.

        `job_outputs` 와 달리 페이지를 먼저 자를 수 없음. 파일명 필터가 간선 탐색 후에야
        적용되기 때문. 비용은 실패 run 수에 비례.

        `status_msg` 는 원문 그대로 반환. `stage_outputs` 와 같은 이유로 SQL 에서 JSON
        캐스팅하지 않음.

        Args:
            job_id: 대상 Job.
            stages: 화면 칸 이름. 비어 있으면 전체 단계.
            file_name: 파일명 부분 일치. `%` · `_` 는 문자 그대로 검색.
            page: 1부터 시작하는 페이지 번호.
            size: 페이지당 건수.
            run_id: run_id 정확 일치. 비어 있으면 전체 run.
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
        """Job 목록 한 페이지와 필터 적용 후 전체 건수.

        `ORDER BY` 에 `job_id` 를 추가한 이유는 `created_at` 이 같은 Job 이 페이지 경계에서
        중복 · 누락되는 것을 방지하기 위함.

        Args:
            q: 제목 부분 일치. 대소문자 무시.
            state: `orc_job.status` 값. 콤마로 여러 값 지정 (`DRAFT,RUNNING`).
                모르는 값은 0건. 오타로 500 을 내는 것보다 나은 선택이기 때문.
            page: 1부터 시작하는 페이지 번호.
            size: 페이지당 건수.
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
        """상태별 Job 수. 필터와 무관한 전체 집계.

        화면 상단 상태 칩의 건수. 필터를 걸어도 다른 상태의 건수를 보여 주기 위함.
        """
        rows = self._conn.execute(
            "SELECT status, count(*) AS n FROM ardp.orc_job GROUP BY status"
        ).fetchall()
        return {row["status"]: int(row["n"]) for row in rows}

    def job_activity(self, job_ids: Sequence[int]) -> dict[int, datetime]:
        """Job 별 run 의 최근 변경 시각. 진행률의 기준 시각.

        최신 시도로 거르지 않음. 옛 시도의 시각이 더 이르므로 `max` 결과가 같기 때문.
        `completed_at` · `requested_at` · `created_at` 순으로 첫 값을 사용. 완료 전 run 은
        앞 컬럼이 비어 있어 하나만 보면 시각이 비기 때문.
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
        """`(component_nm, module_nm, status, 건수)` 목록. `python -m src status` 출력용.

        run 별 최신 시도 기준. 열린 run 수가 줄지 않으면 정체 신호.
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
        """`(component_nm, module_nm)` 별 집계. 컴포넌트 KPI 계산용 (`stages/kpi.py`).

        - run 별 최신 시도 기준. 재시도 끝에 성공한 run 은 성공 1건
        - 내용 수치는 성공 콜백의 `status_msg`(계보 정보)에서 추출. 형식은 컴포넌트 소관이라
          JSON 이 아니거나 해당 키가 없을 수 있음. 그런 run 은 합계에서 제외되고, 값이 있는
          run 이 없으면 합계는 0 이 아니라 `None`
        - `avg_seconds` 는 전송 시각부터 콜백까지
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
        """모듈에서 가장 최근에 성공한 시도의 계보 정보(`status_msg` JSON). 없으면 `None`."""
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
        """1단계 시작 시각이 기간 안인 Job. 한국 시간 기준 `[date_from, date_to)`.

        시작 시각 내림차순. 미시작 Job 과 실행 중인 Job 은 제외.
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
        """처리 시간 분석에 표시할 Job 정보. `job_id` 순이며 없는 `job_id` 는 제외.

        `review_stages` · `standby_stages` 는 검수 대기가 섞였을 수 있는 칸의 판정에 사용.
        """
        return self._conn.execute(
            "SELECT job_id, title, status, parameters, review_stages, standby_stages"
            " FROM ardp.orc_job WHERE job_id = ANY(%s::bigint[]) ORDER BY job_id",
            (list(job_ids),),
        ).fetchall()

    def timing_documents(
        self, job_ids: Sequence[int], *, query: str | None, limit: int
    ) -> list[dict[str, Any]]:
        """Job 들이 처리한 문서 목록. 문서 1건은 수집 run 의 최신 시도 1행.

        `started_at` · `ended_at` 은 그 문서(`doc_id`)에 속한 시도들의 최초 전송 · 최종 완료
        시각, `failed_attempts` 는 실패 · 취소 시도 수. `query` 는 문서 이름 부분 일치
        (대소문자 무시).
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
        """Job 의 모든 run 시도(재시도 포함)와 계보 step 시각의 처음 · 끝.

        - `doc_id` 를 주면 그 문서의 run 과 문서 없는 Job 단위 run(판 스냅샷 · 제안 가져오기 ·
          관계 분석 · 패키지)만 반환
        - `first_step_at` · `last_step_at` 은 성공 시도 계보의 모든 `started_at` · `ended_at` 중
          처음 · 끝. 실패 시도는 계보가 없어 `NULL`
        - `reason` 은 성공이 아닌 시도의 사유(`status_msg` 앞 500자)
        - `doc_name` · `doc_msg` 는 문서의 뿌리 run(수집) 값. `timing_attempts` 와 같은 이유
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
        """창별로 같은 모듈에서 그 시간대에 전송 상태였던 시도. 전체 Job 대상.

        창은 `(module_id, 시작, 끝)` 이고 결과의 `window` 가 0부터 시작하는 창 순번.
        미전송 시도(`REQUESTED`, `requested_at` 이 선점 시각)는 제외. 계보 step 의 처음 · 끝도
        반환. 컴포넌트가 그 run 을 실제로 처리한 구간이라 직렬 처리 여부 판단에 사용.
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
        """Job 의 run 별 최신 시도와 전체 시도 수. 옛 시도의 계보는 미조회.

        `include_points=False` 면 계보 대신 의미 분석의 Chunk 수만 반환하고 원본 문서 조인을 생략.

        `info`(계보 JSON)는 step 기록을 남기는 칸(`timing.STEP_STAGES`)의 성공 시도만 읽음.
        나머지 칸의 `status_msg` 는 시각 계산에 불필요하고 크기 때문.

        `input_name` 은 문서의 뿌리 run(`run_id = doc_id`)의 원본 파일명. 뒤 단계 run 의 입력은
        앞 단계 산출물(`document.json` 등)이라 자기 이름으로는 원본 문서를 알 수 없기 때문.
        뿌리 run 이 없으면 그 run 자신의 이름. `doc_msg` 는 뿌리 run 의 `status_msg` 원문이며
        파일 크기(`size_bytes`)는 호출자가 파이썬에서 추출. JSON 보장이 없어 SQL 에서 캐스팅하지
        않기 때문.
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
        """단계별 시간대와 겹치는 처리 구간. 전체 Job 의 성공 시도 계보 step 시각으로 계산.

        처리 단위는 의미 분석이 Chunk, 나머지는 run. 구간은 그 단위 step 들의
        [가장 이른 `started_at`, 가장 늦은 `ended_at`]. 시각 형식이 틀린 step 은 무시.
        시간대 필터는 `requested_at` · `completed_at` 으로 먼저 걸러 계보 JSON 을 펼칠 행을 줄임.
        계보 시각은 항상 그 둘 사이라 누락 없음.

        Args:
            spans: `stage_id` 별 [시작, 끝]. `stages/concurrency.py` 의 `span_of` 결과.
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
        """날짜별 종료 Job 수. `{날짜: {"done": n, "failed": n}}`, 종료 Job 이 없는 날은 키 없음.

        날짜는 `tz` 기준 달력. 종료 시각이 `status_changed_at` 이라 재실행 후 다시 닫힌 Job 은
        마지막 종료일에 1회만 집계.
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
        """`(실패 후 재시도된 run 수, 전체 run 수)`. 재시도율 계산용.

        시도가 둘 이상이고 실패가 있는 run 만 집계. 범위 재수행이 연 시도는 실패 없이도
        순번이 오르므로 순번만 보면 재수행이 재시도로 집계되기 때문.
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

    # ── ⑥ Job 수명 주기 ────────────────────────────────────────────

    def create_job(
        self,
        *,
        title: str,
        parameters: dict | None,
        supersedes_job_id: int | None = None,
        priority: int = 0,
        review_stages: Sequence[str] = (),
    ) -> int:
        """`DRAFT` 상태의 Job 생성 후 `job_id` 반환 (`OR-IF-003`).

        대상 등록은 `register_targets()` 담당.

        - 기본 상태가 `DRAFT` 인 이유는 저장만 한 Job 이 사용자 시작 없이 실행되지 않게 하기 위함
        - `parameters` 는 해석하지 않고 보관. 컴포넌트에 그대로 전달
        - `supersedes_job_id` 는 데이터 버전 사슬 (ddl/009). 존재 검증은 호출자 담당
        - `review_stages` 는 검수가 걸린 칸 (ddl/023). 칸 이름 검증은 호출자 담당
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

    # ── 등록: 접속 정보 사본 고정과 대상 run 생성 ───────────────────
    #
    # 아래 메서드 일부는 커넥터 소유 테이블(`con_scans` · `con_scan_items` ·
    # `con_connections`)을 읽음. 두 컴포넌트가 같은 `ardp` 스키마를 쓰기로 한 결정이며,
    # 그 결과 등록이 HTTP 왕복 없이 한 트랜잭션에서 끝남.
    #
    # 커넥터 테이블은 읽기 전용. 쓰면 소유자가 둘이 되어 마지막 쓰기 주체를 알 수 없기 때문.

    def scans_for_registration(self, scan_ids: Sequence[int]) -> list[ScanRef]:
        """등록 전 검증용 스캔 정보. 상태 · 선택 건수 · 커넥션과 그 방향.

        여기서 거르지 않으면 대상 0건 Job 이 저장된 뒤 시작 시점에야 닫힘.
        `con_connections` 조인은 커넥션이 원천용인지 확인하기 위함. 목적지 방향 검사와 짝.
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
        """스캔들이 쓰는 커넥션을 Job 접속 정보 사본으로 복사. 생성 행 수 반환.

        - 커넥션당 1행. 여러 스캔이 같은 커넥션을 써도 사본은 하나이며 `DISTINCT` 와
          부분 유니크 인덱스가 보장
        - 재호출해도 안전 (`ON CONFLICT DO NOTHING`)
        - 커밋하지 않음. 등록 트랜잭션에 포함되기 때문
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
        """목적지 후보 커넥션. 없으면 `None`.

        `config` 와 `secret` 은 미조회. 사본은 SQL 이 직접 복사하므로 파이썬을 거칠 필요가
        없고, 거치면 비밀번호가 로그에 남을 경로가 늘기 때문.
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
        """목적지 커넥션을 Job 접속 정보 사본으로 복사. `job_connection_id` 반환.

        `snapshot_sources` 와 같은 방식. 등록 요청은 커넥션 번호만 주고 값은
        `con_connections` 에서 복사. 호출 전에 `connection_for_destination` 으로 존재와
        방향(`destination`)을 검증해야 함.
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
        """선택된 스캔 항목을 1단계 run 으로 생성. 생성 run 수 반환.

        SQL 한 문장으로 처리. 대상이 수만 건이라 행마다 파이썬을 왕복하면 등록이 느리고,
        중간에 끊기면 run 이 일부만 생긴 Job 이 남기 때문. 같은 이유로 `run_id` 도 DB 가
        계산 (`schema/ddl/002_run_identity.sql`).

        - `input_uri` 는 `con_scan_items.source_path` 그대로. FTP 는 경로, PostgreSQL 은
          `schema.table` 이라 변환하면 유형별 분기가 생기기 때문
        - `DISTINCT ON (run_id)` 는 두 스캔의 대상이 겹칠 때 하나로 합침. 나중 스캔의 이름을 유지
        - `input_name` 은 `con_scan_items.name` 의 사본. 재스캔이 원본을 지우므로
          조회 시점 조인 불가
        - `snapshot_sources()` 를 먼저 호출해야 함. 사본이 없으면 조인이 비어 0건
        - `doc_id` 는 자기 `run_id`. 수집 run 이 문서의 뿌리이기 때문 (ddl/017)
        - 커밋하지 않음. 등록 트랜잭션에 포함되기 때문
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

    # ── 재실행: 옛 Job 의 사본과 대상을 새 Job 으로 복사 ─────────────
    #
    # 스캔은 다시 읽지 않음. Job 은 `scan_ids` 를 저장하지 않고, 스캔은 재스캔 · 삭제로
    # 바뀌거나 사라지기 때문. 옛 Job 이 실제로 처리한 사본과 1단계 run 이 대상의 정본.

    def copy_connections(self, from_job_id: int, to_job_id: int) -> dict[int, int]:
        """옛 Job 의 접속 정보 사본을 새 Job 으로 복사. `{옛 번호: 새 번호}` 반환.

        - 값은 SQL 이 직접 복사. `config` · `secret` 이 파이썬을 거치지 않게 하기 위함
          (`connection_for_destination` 과 같은 이유)
        - 현재 `con_connections` 가 아니라 옛 사본을 복사. 그사이 커넥션이 바뀌거나
          삭제돼도 옛 Job 과 같은 원천을 보기 위함
        - 커밋하지 않음. 재실행 트랜잭션에 포함되기 때문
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
        """옛 Job 의 1단계 run 으로 새 Job 의 1단계 run 생성. 생성 run 수 반환.

        `register_targets` 와 같은 방식이며 원천만 다름. 스캔 항목 대신 옛 run 의
        `input_uri` · `input_name` 을 읽고, 시도가 여럿이면 마지막 시도의 이름을 사용.
        `run_id` 는 새 `job_id` 와 새 사본 번호로 DB 가 재계산.

        `connection_map` 에 없는 사본을 가리키는 옛 run 은 제외. 1단계 run 은 등록 때 항상
        사본을 가리키므로 정상 경로에서는 발생하지 않음.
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
        """Job 접속 정보 사본 1행. 없으면 `None`."""
        row = self._conn.execute(
            _JOB_CONNECTION_COLUMNS + " WHERE job_connection_id = %s",
            (job_connection_id,),
        ).fetchone()
        return to_job_connection(row) if row else None

    def destination_of(self, job_id: int) -> JobConnection | None:
        """Job 의 목적지 사본. 없으면 `None`. 목적지 전송 단계를 열 수 있는지 판정에 사용."""
        row = self._conn.execute(
            _JOB_CONNECTION_COLUMNS + " WHERE job_id = %s AND direction_type = 'destination'",
            (job_id,),
        ).fetchone()
        return to_job_connection(row) if row else None

    def start_job(self, job_id: int) -> bool:
        """Job 을 `DRAFT` 에서 `RUNNING` 으로 전환 (`OR-IF-004`). 재호출 시 `False`."""
        row = self._conn.execute(
            "UPDATE ardp.orc_job SET status = %s, status_changed_at = now()"
            " WHERE job_id = %s AND status = %s RETURNING job_id",
            (JobStatus.RUNNING.value, job_id, JobStatus.DRAFT.value),
        ).fetchone()
        return row is not None

    def delete_job(self, job_id: int) -> bool:
        """Job 1건 삭제. 삭제했으면 `True`.

        종속 행은 FK 가 삭제 (`orc_run` · `orc_job_connection` · `orc_run_edge` 가
        `ON DELETE CASCADE`). 버전 사슬(`supersedes_job_id`)은 `ON DELETE SET NULL` 이라
        다음 버전 Job 은 남고 사슬만 끊김.

        실행 중 Job 의 삭제 차단은 호출자 담당. 이 메서드는 재호출 시 `False` 만 보장.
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
        """Job 이 속한 버전 계열 전체 (`OR-IF-008`). 뿌리까지 올라간 뒤 모든 자손을 탐색.

        `(component_nm, module_nm)` 은 발행 단계이며 호출자가 지정. `published_at` 은 그
        단계 run 의 마지막 `COMPLETED` 시각. 생성 순 정렬이며 모르는 Job 이면 빈 목록.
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
        """`REGISTERED` run 이 남아 있는 `RUNNING` Job 의 ID 목록. `activate()` 대상.

        `DRAFT` 는 제외. 사용자가 시작해야 `RUNNING` 이 되기 때문.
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
        """run 이 0건인 `RUNNING` Job 의 ID 목록. 대상 없이 시작된 Job.

        닫지 않으면 영구히 남으므로 호출자가 `abort_job()` 으로 종료 (`OR-103`).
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
        """열린 run 이 없는 Job 을 `DONE` 으로 종료. `DONE` 으로 닫았으면 `True`.

        - 커밋하지 않음. 콜백 트랜잭션에 포함되기 때문
        - 조건부 UPDATE 라 두 콜백이 동시에 호출해도 1행만 변경
        - 호출 지점은 `stages/external.py` 의 `_settle()` 하나
        - 열린 run 이 모두 `STANDBY` 면 `RUNNING` 을 `STANDBY`(검수 대기)로 전환하고 `False`
          (ddl/019). `STANDBY` Job 도 반려로 열린 run 이 없어지면 `DONE` 으로 종료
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
        # 열린 run 이 모두 검수 대기면 Job 도 검수 대기. 검수 요청 목록이 이 상태로 필터링.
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
        """`RUNNING` Job 을 `FAILED` 로 닫고 사유 기록. 조건부 UPDATE 라 재호출 시 `False`.

        사용처는 대상 0건(`OR-103`)과 발행 단계의 목적지 없음(`OR-203`).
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

    # ── ⑦ 계보: run 사이의 입력 관계 (ddl/007) ──────────────────────
    #
    # 시도 이력은 run 행이 담당. 여기는 어느 run 이 어느 run 의 산출물을 입력으로 썼는지 기록.
    # 다음 run 을 INSERT 하는 트랜잭션에서 기록하며 커밋은 호출자 담당.

    def link_inputs(self, child: Run, parents: Sequence[Run]) -> int:
        """자식 시도가 부모 시도들의 산출물을 입력으로 받았음을 기록. 생성 간선 수 반환.

        - 부모는 `output_uri` 가 있는 성공 시도여야 함. 아니면 `ValueError`
        - 부모와 자식은 같은 Job 의 다른 run 이어야 함. FK 보다 먼저 사유를 담아 `ValueError`
        - 재호출해도 간선은 1벌 (`ON CONFLICT DO NOTHING`). 배리어의 형제 콜백이 같은
          자식을 두 번 열어도 중복 없음
        - 단계 순서는 호출자(`stages/external.py` 의 `open_next`)가 단계 표로 보장

        Raises:
            ValueError: 부모가 다른 Job 이거나 자식 자신이거나, 성공 시도가 아닐 때.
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
        """입력 간선을 `source_seq` 시도에서 `target_seq` 시도로 복사. 복사 행 수 반환.

        재시도는 같은 부모의 같은 산출물을 다시 읽기 때문.
        """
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
        """run 이 부모 또는 자식인 모든 간선. 시도 단위."""
        rows = self._conn.execute(
            _EDGE_COLUMNS + " WHERE parent_run_id = %(run_id)s OR child_run_id = %(run_id)s"
            " ORDER BY parent_run_id, parent_attempt_seq, child_run_id, child_attempt_seq",
            {"run_id": run_id},
        ).fetchall()
        return [to_edge(r) for r in rows]

    def roots_of(self, run_ids: Sequence[str], *, root_module_id: int) -> dict[str, str]:
        """run 별 계보 뿌리. 간선을 거슬러 올라가 닿는 1단계(수집) run 이며 문서의 신원.

        뿌리는 `root_module_id` 의 run 이고 그 `run_id` 가 `document_id`. 부모 없는 run 이
        모두 뿌리는 아님. 판 스냅샷 run 도 의미 분석의 부모지만 문서가 아니기 때문.
        시도별 간선 복사와 무관하게 run 단위로 합치므로 뿌리는 하나. 둘 이상이면 배리어를
        거친 run 이라 한 문서가 아니므로 `ValueError`.

        Raises:
            ValueError: 한 run 의 뿌리가 둘 이상일 때.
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
        """Job 의 간선 최대 `limit` 건. 호출자가 `limit + 1` 을 요청하면 잘림 여부 판정 가능."""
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
        """1단계 run 의 최신 시도 한 페이지. 문서 단위 계보의 뿌리 목록.

        키셋 페이징. `after_run_id` 다음부터 `limit` 건. `run_id`(UUID) 순인 이유는 등록이
        한 문장(`register_targets`)이라 `created_at` 이 모두 같아 페이지 구분이 불가하기 때문.
        화면은 이 순서를 정렬이 아니라 페이지 구분에만 사용.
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
        """Job 안에서 지정한 run 들의 최신 시도. 간선 탐색 후 run 정보를 채우는 데 사용."""
        if not run_ids:
            return []
        rows = self._conn.execute(
            _LATEST + " WHERE r.job_id = %(job_id)s AND r.run_id = ANY(%(ids)s::uuid[])"
            " ORDER BY r.run_id, r.attempt_seq DESC",
            {"job_id": job_id, "ids": list(run_ids)},
        ).fetchall()
        return [to_run(r) for r in rows]

    def stage_edge_counts(self, job_id: int) -> list[dict[str, Any]]:
        """`(부모 단계, 자식 단계)` 짝별 간선 수. Job 계보 그래프용.

        시도 짝이 아니라 run 짝 기준. 재시도가 간선을 복사하므로 시도로 세면 관계 하나가
        여러 개로 보이기 때문.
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
        """Job 의 한 단계에 속한 모든 run 의 최신 시도. 재개 대상 선별에 사용."""
        rows = self._conn.execute(
            _LATEST + " WHERE r.job_id = %s AND r.module_id = %s"
            " ORDER BY r.run_id, r.attempt_seq DESC",
            (job_id, module_id),
        ).fetchall()
        return [to_run(r) for r in rows]

    def completed_runs_in_stage(self, job_id: int, module_id: int) -> list[Run]:
        """Job 의 한 단계에서 최신 시도가 `COMPLETED` 인 run. 배리어가 여는 자식의 부모 목록.

        `completed_in_stage()` 와 마찬가지로 `lock_stage()` 호출 후에 읽어야 정확함.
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

    # ── ⑧ 재개: 백필 · 재실행 API ──────────────────────────────────

    def retry_failed(
        self,
        run: Run,
        *,
        retry_budget: int,
        backfill_engine_run_id: str | None,
        reopened_by: str | None = None,
        include_aborted: bool = False,
    ) -> bool:
        """`FAILED` run 에 새 시도 행과 재시도 한계를 부여. 생성했으면 `True`.

        - `run_id` 는 유지. 산출물 위치가 같고 중복 생성은 PK 가 차단
        - `retry_limit = 현재 시도 + retry_budget`. 3회 실패 후 예산 3 이면 시도 4 · 5 · 6 허용
        - 입력 간선을 새 시도로 복사. 같은 부모의 같은 산출물을 다시 읽기 때문
        - 대상 상태가 아니면 무시. 열린 run 은 이미 진행 중이고, 성공한 run 의 재계산은 새 Job
        - 연 주체는 둘 중 하나. 엔진 백필이면 `backfill_engine_run_id`, 재실행 API 면
          `reopened_by` (ddl/012). 둘 다 `None` 이면 `ValueError`
        - `include_aborted=True` 면 `ABORTED` run 도 대상. run 을 지정해 재실행할 때만 사용하며
          단계 재실행은 취소된 run 을 제외

        Raises:
            ValueError: `backfill_engine_run_id` 와 `reopened_by` 가 모두 `None` 일 때.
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
        """성공한 발행 run 에 새 시도 생성. 옛 버전 복원의 실제 동작 (`OR-IF-009`).

        `retry_failed` 와 대칭. 그쪽은 `FAILED` 에만, 여기는 `COMPLETED` 에만 시도를 엶.
        `run_id` 는 유지(같은 Job · 번들 · 목적지)하고 `attempt_seq + 1`. 입력 간선은 새 시도로
        복사. 열린 시도가 있으면 `orc_run_one_open_attempt_idx` 가 막아 `None`. 성공 시 새
        시도 번호 반환. 발행 단계인지는 호출자가 판정. 다른 단계의 재실행은 재계산이라 새 Job.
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
                # 발행은 n-file 이라 항상 None. 시도 간 값 일치를 위해 그대로 복사.
                "doc_id": run.doc_id,
            },
        ).fetchone()
        if row is None:
            return None
        self.copy_input_edges(run.run_id, run.attempt_seq, run.attempt_seq + 1)
        return int(row["attempt_seq"])

    # ── ⑨ 배치 제어: 보류 · 우선순위 · 큐 조회 (ddl/012, docs/design/0003) ──
    #
    # 정책 적용은 `claim()` 의 `_CLAIMABLE` 과 `ORDER BY`. 여기는 그 둘이 읽는 테이블과
    # 컬럼을 변경 · 조회. 커밋은 호출자 담당.

    def holds(self, job_id: int) -> list[Hold]:
        """Job 의 모든 보류 행. 보류가 없으면 빈 목록."""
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
        """보류 행이 하나라도 있는 Job 의 ID 집합. 목록 화면의 `held` 표시용."""
        if not job_ids:
            return set()
        rows = self._conn.execute(
            "SELECT DISTINCT job_id FROM ardp.orc_job_hold WHERE job_id = ANY(%s)",
            (list(job_ids),),
        ).fetchall()
        return {int(r["job_id"]) for r in rows}

    def held_run_ids(self, runs: Sequence[Run]) -> set[str]:
        """현재 보류에 걸린 run 의 ID 집합. 전송 직전 확인용 (`stages/external.py` 의 `_sender`).

        선점과 전송 사이에 보류가 걸린 run 은 전송하지 않기 위함. 배치당 질의 1회.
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
        """보류 설정. `module_id=None` 이면 Job 전체. 이미 있으면 변경 없이 `False`.

        같은 보류의 중복 설정은 오류가 아님. 화면에서 두 번 눌러도 상태는 하나.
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
        """보류 해제. 삭제 행 수 반환.

        `module_id=None` 이면 Job 전체 보류만 해제하고 단계 보류는 유지. 해제된 run 은 다음
        센서 주기에 선점. 전송 경로를 하나로 유지하기 위해 여기서 전송하지 않음.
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
        """Job 우선순위 변경. 이전 값 반환, 모르는 Job 이면 `None`.

        다음 `claim()` 부터 반영. 이미 선점된 행은 기존 배치대로 전송.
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
        """모듈 큐의 현재 건수. `waiting` · `claimed` · `held` · `running` · `failed_1h`.

        - `waiting` 은 `claim()` 이 지금 선점할 수 있는 수. 같은 `_CLAIMABLE` 을 사용
        - `held` 는 선점 여부와 무관하게 보류가 걸린 `REQUESTED` 행. 회수돼도 선점되지 않기 때문
        - `claimed` 는 보류 없이 `stale_minutes` 안에 선점된 `REQUESTED` 행
        - `running` 은 모듈의 `RUNNING` 행 수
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
        """모듈에서 다음에 선점될 Job 목록. Job 당 1행.

        정렬은 `priority DESC, 가장 이른 created_at`. 우선순위 층은 `claim()` 과 같으나, 같은
        우선순위 안에서는 `claim()` 이 Job 별 라운드로빈으로 선점하므로 실제 순서와 다를 수 있음.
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
        """닫힌 Job(`FAILED` · `DONE`)을 `RUNNING` 으로 재개. 재개한 run 이 있을 때만 호출.

        열지 않으면 재개한 run 이 끝나도 `settle_job` 이 0행이라 Job 이 옛 상태로 남기 때문.
        `DRAFT` · `CANCELED` 는 대상 아님. 시작은 사용자 담당이고 취소는 되돌리지 않기 때문.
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

    # ── ⑩ 범위 재수행 · standby · 검수 (ddl/019, docs/design/0008 §3) ──────
    #
    # 새 run 을 만들지 않고 같은 run_id 에 attempt_seq 를 올린 시도를 엶. 산출물 위치가
    # run_id 로 정해지므로 같은 위치에 덮어씀. 커밋은 호출자 담당.

    def start_rerun(self, job_id: int, *, to_stage: str) -> datetime | None:
        """닫힌 Job 이나 검수 대기 Job 을 범위 재수행으로 재개. 재수행 시작 시각 반환.

        `rerun_started_at` 은 현재 시각. 이보다 먼저 만든 시도는 지난 결과라 다시 엶.
        실행 중이거나 `DRAFT` 인 Job 이면 0행이라 `None`.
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
        """칸의 standby 설정 · 해제. 변경 후 칸 목록 반환. 중복 설정해도 1회로 유지."""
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
        """칸의 검수 설정 · 해제 (ddl/023). 변경 후 칸 목록 반환. 중복 설정해도 1회로 유지."""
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
        """닫힌 run 에 새 시도(`attempt_seq + 1`) 생성. 범위 재수행의 덮어쓰기용.

        - `run` 은 최신 시도. terminal 이 아니면 `None`. 열린 시도는 run 당 하나이기 때문
        - `retry_limit = 새 시도 + retry_budget - 1`. 재수행으로 재시도 횟수가 줄지 않게 하기 위함
          (`retry_failed` 와 같은 방식)
        - 입력 간선은 복사하지 않음. 앞 단계도 다시 돌아 부모 시도가 다를 수 있으므로 호출자가
          현재 부모로 `link_inputs()` 호출
        - `status` 는 `REQUESTED`(대기열) 또는 `STANDBY`(검수 대기)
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
        """컴포넌트 호출 없이 이미 닫힌 시도 행 INSERT.

        패스(`COMPLETED`)와 패스할 결과가 없을 때(`FAILED`)에 사용. `previous` 가 있으면 그
        run 의 다음 시도로, 없으면 첫 시도로 INSERT. `previous` 가 열린 시도면 `None`.
        열린 시도는 run 당 하나이기 때문.

        Raises:
            ValueError: `status` 가 terminal 이 아닐 때.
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
        """`REQUESTED` 시도를 `adopt` 의 결과를 채택한 패스로 종료.

        실행 중에 pass 칸 standby 를 설정했을 때 사용. 이미 `REQUESTED` 가 아니면 `None`.
        """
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
        """한 단계의 문서(`doc_id`)별 가장 최근 성공 시도. 패스가 채택할 결과.

        run 이 아니라 문서 기준. 앞 단계를 다시 돌려 `output_uri` 가 바뀌면 자식의 `run_id` 도
        바뀌어 run_id 로는 지난 결과를 찾을 수 없기 때문.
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
        """Job 의 지정 모듈들에서 현재 `status` 인 시도 목록. 실행 중 모드 변경에 사용."""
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
        """지정 모듈들의 `source` 시도를 `target` 으로 전환. 전환 행 수 반환.

        `run_ids` 를 주면 그 run 만 전환. 문서를 골라 승인할 때 사용 (ddl/023).

        사용하는 전환은 `REQUESTED -> STANDBY`(검수 대기) · `STANDBY -> REQUESTED`(승인) ·
        `STANDBY -> ABORTED`(반려). 선점 표시(`requested_at`)는 삭제. 대기열에 다시 들어가면
        처음부터 선점돼야 하기 때문.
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
        """Job 의 열린 시도를 `ABORTED` 로 전환. 전환 행 수 반환 (ddl/021).

        대상은 `REQUESTED` · `STANDBY` · `RUNNING`.

        `RUNNING` 이던 시도만 `aborted_at` 기록. 컴포넌트가 아직 처리 중일 수 있어 in-flight 로
        계속 세고, 늦은 콜백이 오면 해제. 컴포넌트에는 취소를 통지하지 않음.

        `run_id` 를 주면 그 run 만 전환.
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
        """취소된 시도를 컴포넌트가 아직 처리 중일 가능성 여부. `open_count_in` 과 같은 판정.

        전송 후 취소된 시도(`aborted_at`)가 `zombie_minutes` 안이면 `True`. 늦은 콜백이 오면
        `aborted_at` 이 지워져 `False`. `True` 인 동안 새 시도를 열면 옛 시도와 새 시도가 같은
        산출물 위치에 동시에 쓰게 됨.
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
        """취소된 시도에 늦게 온 콜백 처리. `aborted_at` 을 지우고 이전 값 반환.

        컴포넌트가 처리를 마쳤으므로 in-flight 집계에서 제외. 그 시도가 run 의 최신 시도일
        때만 적용. 이후 새 시도가 열렸으면 산출물 폴더가 새 시도 소유라 변경 없이 `None`.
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
        """`STANDBY` Job 을 `RUNNING` 으로 전환. 승인으로 대기열에 run 이 들어갔을 때 사용."""
        row = self._conn.execute(
            "UPDATE ardp.orc_job SET status = %s, status_changed_at = now()"
            " WHERE job_id = %s AND status = %s RETURNING job_id",
            (JobStatus.RUNNING.value, job_id, JobStatus.STANDBY.value),
        ).fetchone()
        return row is not None

    def not_requested(self, runs: Sequence[Run]) -> set[str]:
        """선점한 시도 중 현재 `REQUESTED` 가 아닌 run 의 ID 집합. 전송 직전 확인용 (`_sender`).

        선점과 전송 사이에 검수 대기 · 패스로 바뀐 시도는 전송하지 않기 위함. 시도 단위로 판정.
        run 단위로 보면 같은 run 의 옛 시도가 terminal 이라 모두 걸리기 때문.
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

    # ── ⑪ 에셋 층 입력: 새로 끝난 Job · 단계 ───────────────────────

    def jobs_started_since(self, since: Any, *, limit: int) -> list[tuple[int, Any]]:
        """`DRAFT` 가 아닌 Job 의 `(job_id, status_changed_at)` 목록. 파티션 등록용.

        `since` 이후 상태가 바뀐 Job 만 대상. 실패 · 완료로 바뀐 Job 도 포함. 파티션은 중복
        등록해도 무해하기 때문.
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
        """`since` 이후 단계 전체가 성공으로 끝난 `(Job, 단계)` 목록. 에셋화용.

        단계 완료는 그 Job 의 그 단계 모든 run 의 최신 시도가 `COMPLETED` 인 상태.
        `since` 이후(같은 시각 포함) 끝난 시도가 있는 단계만 후보로 잡고(`orc_run_completed_idx`),
        후보별로 전부 성공인지 판정. 같은 시각을 포함하는 이유는 한 주기의 `limit` 에 잘린
        동시각 단계를 다음 주기가 다시 보기 위함. 재개로 다시 끝난 단계도 다시 반환. 에셋은
        최신 실체화를 보여 주기 때문.

        반환 행: `job_id` · `module_id` · `component_nm` · `module_nm` · `runs`(수) ·
        `output_uris`(산출물, 생성 순) · `versions` · `done_at`(마지막 완료 시각) ·
        `attempts`(`(run_id, attempt_seq, component_version)`, run_id 순). 에셋 층은
        `attempts` 로 결과 집합의 data version 을 계산.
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
