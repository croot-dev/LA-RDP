"""오케스트레이터 DB 읽기. 봉인 대상 run 을 서버 측 커서로 한 줄씩 조회한다.

읽기만 한다. 읽는 테이블과 컬럼은 설계서 §3.3 이고 `REQUIRED_COLUMNS` 와 같아야 한다.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .contents import JobRow, RunRow

JOB_SQL = "SELECT title, parameters, created_at FROM ardp.orc_job WHERE job_id = %(job_id)s"

#: 목적지 접속 정보 복사본. 커넥터가 수집할 때 같은 테이블을 같은 방식으로 읽는다.
JOB_CONNECTION_SQL = """
SELECT connection_type, config, secret
  FROM ardp.orc_job_connection
 WHERE job_connection_id = %(job_connection_id)s
"""

#: run 마다 최신 시도 하나와, 그 시도에 연결된 부모 run 목록. 엣지는 시도별로 기록되므로
#: `child_attempt_seq` 조건이 없으면 실패한 이전 시도의 부모가 섞인다.
RUNS_SQL = """
WITH latest AS (
    SELECT DISTINCT ON (run_id) *
      FROM ardp.orc_run
     WHERE job_id = %(job_id)s
     ORDER BY run_id, attempt_seq DESC
)
SELECT l.run_id, c.component_nm, m.module_nm, l.status, l.attempt_seq,
       l.input_uri, l.output_uri, l.component_version, l.status_msg,
       l.requested_at, l.completed_at, l.doc_id,
       coalesce(array_agg(e.parent_run_id) FILTER (WHERE e.parent_run_id IS NOT NULL),
                '{}') AS parent_run_ids
  FROM latest l
  JOIN ardp.orc_component_module m ON m.module_id = l.module_id
  JOIN ardp.orc_component c        ON c.component_id = m.component_id
  LEFT JOIN ardp.orc_run_edge e    ON e.child_run_id = l.run_id
                                  AND e.child_attempt_seq = l.attempt_seq
 GROUP BY l.run_id, c.component_nm, m.module_nm, l.status, l.attempt_seq, l.input_uri,
          l.output_uri, l.component_version, l.status_msg, l.requested_at, l.completed_at,
          l.doc_id
"""

#: 봉인 run 첫 시도의 요청 시각. 팩 파일 이름에 쓴다.
FIRST_REQUESTED_SQL = "SELECT min(requested_at) FROM ardp.orc_run WHERE run_id = %(run_id)s"

#: 패키저가 읽는 테이블과 컬럼. 오케스트레이터가 이름을 바꾸면 `doctor` 가 여기서 찾아낸다.
REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "orc_job": ("job_id", "title", "parameters", "created_at"),
    "orc_run": (
        "run_id",
        "attempt_seq",
        "job_id",
        "module_id",
        "status",
        "input_uri",
        "output_uri",
        "component_version",
        "status_msg",
        "requested_at",
        "completed_at",
        "doc_id",
    ),
    "orc_component_module": ("module_id", "component_id", "module_nm"),
    "orc_component": ("component_id", "component_nm"),
    "orc_run_edge": ("parent_run_id", "child_run_id", "child_attempt_seq"),
    "orc_job_connection": ("job_connection_id", "connection_type", "config", "secret"),
}

COLUMNS_SQL = """
SELECT table_name, column_name
  FROM information_schema.columns
 WHERE table_schema = 'ardp' AND table_name = ANY(%(tables)s)
"""

#: 서버 측 커서가 한 번에 가져오는 행 수.
FETCH_SIZE = 2000


class JobNotFound(LookupError):
    """`orc_job` 에 없는 job_id 다."""


class ConnectionNotFound(LookupError):
    """`orc_job_connection` 에 없는 job_connection_id 다."""


class Database:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self._dsn, row_factory=dict_row, connect_timeout=5)

    def job(self, job_id: int) -> JobRow:
        with self._connect() as conn:
            row = conn.execute(JOB_SQL, {"job_id": job_id}).fetchone()
        if row is None:
            raise JobNotFound(f"모르는 job: {job_id}")
        return JobRow(str(row["title"]), dict(row["parameters"] or {}), row["created_at"])

    def job_connection(self, job_connection_id: int) -> tuple[str, dict[str, Any], str | None]:
        """`(connection_type, config, secret)`. 비밀번호가 담기므로 로그에 쓰지 않는다."""
        with self._connect() as conn:
            row = conn.execute(
                JOB_CONNECTION_SQL, {"job_connection_id": job_connection_id}
            ).fetchone()
        if row is None:
            raise ConnectionNotFound(f"모르는 job_connection_id: {job_connection_id}")
        return str(row["connection_type"]), dict(row["config"] or {}), row["secret"]

    def first_requested_at(self, run_id: str) -> datetime | None:
        with self._connect() as conn:
            row = conn.execute(FIRST_REQUESTED_SQL, {"run_id": run_id}).fetchone()
        return row["min"] if row else None

    def runs(self, job_id: int) -> Iterator[RunRow]:
        with self._connect() as conn, conn.cursor(name="bundling_runs") as cur:
            cur.itersize = FETCH_SIZE
            cur.execute(RUNS_SQL, {"job_id": job_id})
            for r in cur:
                yield RunRow(
                    run_id=str(r["run_id"]),
                    component_nm=r["component_nm"],
                    module_nm=r["module_nm"],
                    status=r["status"],
                    attempt_seq=int(r["attempt_seq"]),
                    input_uri=r["input_uri"],
                    output_uri=r["output_uri"],
                    component_version=r["component_version"],
                    status_msg=r["status_msg"],
                    requested_at=r["requested_at"],
                    completed_at=r["completed_at"],
                    parent_run_ids=tuple(str(p) for p in r["parent_run_ids"]),
                    doc_id=str(r["doc_id"]) if r["doc_id"] is not None else None,
                )

    def missing_columns(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(COLUMNS_SQL, {"tables": list(REQUIRED_COLUMNS)}).fetchall()
        present = {(r["table_name"], r["column_name"]) for r in rows}
        return [
            f"{table}.{column}"
            for table, columns in REQUIRED_COLUMNS.items()
            for column in columns
            if (table, column) not in present
        ]


__all__ = [
    "COLUMNS_SQL",
    "ConnectionNotFound",
    "Database",
    "JOB_CONNECTION_SQL",
    "JOB_SQL",
    "JobNotFound",
    "REQUIRED_COLUMNS",
    "RUNS_SQL",
]
