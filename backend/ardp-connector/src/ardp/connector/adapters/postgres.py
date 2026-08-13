"""`SpecStorePort` 의 Postgres 구현 — 제어면의 영속.

`ardp` DB 에 산다. 워크플로우 엔진의 저장소(`dagster` DB)와 «다른 데이터베이스»다 —
엔진을 바꾸기로 하면 그쪽을 통째로 버릴 수 있어야 하기 때문이다
(infra/compose/postgres/init/00-databases.sh).

── 스키마를 «코드 안에» 두는 이유 ──────────────────────────────────
마이그레이션 도구를 아직 들이지 않았다. 파일로 빼면 패키지 데이터가 되고,
그러면 네이티브 아티팩트에서 리소스 경로 문제가 생긴다(`test_08`). 지금 크기는
상수 하나면 충분하고, 테이블이 진짜로 진화하기 시작할 때 도구를 들이면 된다.

전부 `IF NOT EXISTS` 다 — `ensure_schema()` 는 부팅마다 불려도 안전해야 한다.

── 풀을 쓰는 이유 ──────────────────────────────────────────────────
컴포넌트 API 는 요청을 «동시에» 받는다. 연결 하나를 공유하면 두 요청이 같은
커서를 밟고, 그 증상은 부하가 있을 때만 나타난다.
"""

from __future__ import annotations

import json

from ardp.connector.domain import (
    CollectState,
    Connection,
    ConnectionKind,
    ConnectionState,
    Scan,
    ScannedFile,
    ScanState,
    ScanSummary,
    Spec,
    SpecFile,
    SpecOptions,
    SpecState,
)
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS connection (
    id          text PRIMARY KEY,
    name        text NOT NULL,
    kind        text NOT NULL,
    root_path   text NOT NULL DEFAULT '',
    state       text NOT NULL DEFAULT 'unchecked',
    message     text NOT NULL DEFAULT '',
    checked_at  text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS spec (
    id            text PRIMARY KEY,
    name          text NOT NULL,
    connection_id text NOT NULL REFERENCES connection(id) ON DELETE CASCADE,
    options       jsonb NOT NULL DEFAULT '{}'::jsonb,
    state         text NOT NULL DEFAULT 'draft',
    created_at    text NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS scan (
    id            text PRIMARY KEY,
    connection_id text NOT NULL,
    spec_id       text,
    state         text NOT NULL DEFAULT 'running',
    summary       jsonb NOT NULL DEFAULT '{}'::jsonb,
    error         text NOT NULL DEFAULT '',
    started_at    text NOT NULL DEFAULT '',
    ended_at      text NOT NULL DEFAULT ''
);

-- 스캔 결과 · 고객의 선택 · 수집 진행이 «한 행»에 있다. 화면이 그 셋을 같은
-- 행에 보여주기 때문이다. 나누면 목록 한 번에 조인이 셋 붙는다.
CREATE TABLE IF NOT EXISTS spec_file (
    id            text PRIMARY KEY,
    spec_id       text NOT NULL REFERENCES spec(id) ON DELETE CASCADE,
    path          text NOT NULL,
    name          text NOT NULL,
    ext           text NOT NULL DEFAULT '',
    size_bytes    bigint NOT NULL DEFAULT 0,
    modified_at   text NOT NULL DEFAULT '',
    selected      boolean NOT NULL DEFAULT false,
    excluded      boolean NOT NULL DEFAULT false,
    collect_state text NOT NULL DEFAULT 'pending',
    object_key    text NOT NULL DEFAULT '',
    source_hash   text NOT NULL DEFAULT '',
    collected_at  text NOT NULL DEFAULT ''
);

-- 목록은 언제나 spec 하나 안에서 경로 순으로 나온다. 화면의 페이지네이션이
-- 그 순서 위에서 돈다 — 순서가 흔들리면 2페이지에 1페이지의 행이 다시 나온다.
CREATE INDEX IF NOT EXISTS spec_file_by_spec ON spec_file (spec_id, path);
"""


class PostgresSpecStore:
    """`SpecStorePort`. 검색·페이지네이션을 **DB 에서** 한다.

    전부 읽어 와서 파이썬에서 자르면 원천이 커질수록 컴포넌트의 메모리가
    목록 크기를 따라간다. 237개일 때는 안 보이고 20만 개일 때 보인다.
    """

    name = "postgres"

    def __init__(self, dsn: str, *, min_size: int = 1, max_size: int = 8) -> None:
        self._pool = ConnectionPool(
            dsn, min_size=min_size, max_size=max_size, kwargs={"row_factory": dict_row}, open=True
        )

    def close(self) -> None:
        self._pool.close()

    def ensure_schema(self) -> None:
        """부팅 때 한 번. **멱등이다** — 리로드·재시도·파드 두 개가 정상이다."""
        with self._pool.connection() as conn:
            conn.execute(SCHEMA_SQL)

    # ── 연결 ───────────────────────────────────────────────────────
    def put_connection(self, connection: Connection) -> Connection:
        with self._pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO connection (id, name, kind, root_path, state, message, checked_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name, kind = EXCLUDED.kind,
                    root_path = EXCLUDED.root_path, state = EXCLUDED.state,
                    message = EXCLUDED.message, checked_at = EXCLUDED.checked_at
                """,
                (
                    connection.id,
                    connection.name,
                    str(connection.kind),
                    connection.root_path,
                    str(connection.state),
                    connection.message,
                    connection.checked_at,
                ),
            )
        return connection

    def get_connection(self, connection_id: str) -> Connection | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT * FROM connection WHERE id = %s", (connection_id,)
            ).fetchone()
        return _connection_of(row) if row else None

    def list_connections(self) -> list[Connection]:
        with self._pool.connection() as conn:
            rows = conn.execute("SELECT * FROM connection ORDER BY name").fetchall()
        return [_connection_of(r) for r in rows]

    def delete_connection(self, connection_id: str) -> int:
        """`ON DELETE CASCADE` 가 spec · spec_file 까지 데려간다."""
        with self._pool.connection() as conn:
            cursor = conn.execute("DELETE FROM connection WHERE id = %s", (connection_id,))
        return cursor.rowcount

    # ── 정의 ───────────────────────────────────────────────────────
    def put_spec(self, spec: Spec) -> Spec:
        with self._pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO spec (id, name, connection_id, options, state, created_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name, options = EXCLUDED.options,
                    state = EXCLUDED.state
                """,
                (
                    spec.id,
                    spec.name,
                    spec.connection_id,
                    json.dumps({"include_archives": spec.options.include_archives}),
                    str(spec.state),
                    spec.created_at,
                ),
            )
        return spec

    def get_spec(self, spec_id: str) -> Spec | None:
        with self._pool.connection() as conn:
            row = conn.execute("SELECT * FROM spec WHERE id = %s", (spec_id,)).fetchone()
        return _spec_of(row) if row else None

    def list_specs(self, *, state: str = "") -> list[Spec]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM spec WHERE (%s = '' OR state = %s) ORDER BY name",
                (state, state),
            ).fetchall()
        return [_spec_of(r) for r in rows]

    # ── 스캔 ───────────────────────────────────────────────────────
    def put_scan(self, scan: Scan) -> Scan:
        with self._pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO scan
                    (id, connection_id, spec_id, state, summary, error, started_at, ended_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    state = EXCLUDED.state, summary = EXCLUDED.summary,
                    error = EXCLUDED.error, ended_at = EXCLUDED.ended_at
                """,
                (
                    scan.id,
                    scan.connection_id,
                    scan.spec_id,
                    str(scan.state),
                    json.dumps(
                        {
                            "files": scan.summary.files,
                            "total_bytes": scan.summary.total_bytes,
                            "unreadable": list(scan.summary.unreadable),
                        }
                    ),
                    scan.error,
                    scan.started_at,
                    scan.ended_at,
                ),
            )
        return scan

    def get_scan(self, scan_id: str) -> Scan | None:
        with self._pool.connection() as conn:
            row = conn.execute("SELECT * FROM scan WHERE id = %s", (scan_id,)).fetchone()
        return _scan_of(row) if row else None

    # ── 파일 ───────────────────────────────────────────────────────
    def replace_spec_files(self, spec_id: str, files: list[SpecFile]) -> int:
        """**한 트랜잭션 안에서** 지우고 넣는다.

        나누면 그 사이에 목록을 연 사람이 «빈 목록»을 보고 스캔이 실패했다고 읽는다.
        """
        with self._pool.connection() as conn, conn.transaction():
            conn.execute("DELETE FROM spec_file WHERE spec_id = %s", (spec_id,))
            if files:
                conn.cursor().executemany(
                    """
                    INSERT INTO spec_file
                        (id, spec_id, path, name, ext, size_bytes, modified_at,
                         selected, excluded, collect_state, object_key, source_hash, collected_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    [
                        (
                            f.id,
                            f.spec_id,
                            f.file.path,
                            f.file.name,
                            f.file.ext,
                            f.file.size_bytes,
                            f.file.modified_at,
                            f.selected,
                            f.excluded,
                            str(f.collect_state),
                            f.object_key,
                            f.source_hash,
                            f.collected_at,
                        )
                        for f in files
                    ],
                )
        return len(files)

    def list_spec_files(
        self, spec_id: str, *, query: str = "", offset: int = 0, limit: int = 50
    ) -> tuple[list[SpecFile], int]:
        #: 전체 개수를 «같은 쿼리»에서 낸다. 따로 세면 두 값이 다른 순간의 것이 되고,
        #: 화면은 「총 237개」라면서 12페이지에 아무것도 없는 상태가 된다.
        sql = """
            SELECT *, COUNT(*) OVER () AS total
            FROM spec_file
            WHERE spec_id = %s AND (%s = '' OR name ILIKE %s OR path ILIKE %s)
            ORDER BY path
            OFFSET %s LIMIT %s
        """
        needle = f"%{query}%"
        with self._pool.connection() as conn:
            rows = conn.execute(sql, (spec_id, query, needle, needle, offset, limit)).fetchall()
        if not rows:
            return [], self._count(spec_id, query)
        return [_spec_file_of(r) for r in rows], int(rows[0]["total"])

    def _count(self, spec_id: str, query: str) -> int:
        """마지막 페이지 «뒤»를 물으면 행이 0개라 윈도우 함수가 답하지 못한다."""
        needle = f"%{query}%"
        with self._pool.connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total FROM spec_file
                WHERE spec_id = %s AND (%s = '' OR name ILIKE %s OR path ILIKE %s)
                """,
                (spec_id, query, needle, needle),
            ).fetchone()
        return int(row["total"]) if row else 0

    def set_selection(self, spec_id: str, file_ids: list[str], *, selected: bool) -> int:
        return self._flag(spec_id, file_ids, "selected", selected)

    def set_excluded(self, spec_id: str, file_ids: list[str], *, excluded: bool) -> int:
        return self._flag(spec_id, file_ids, "excluded", excluded)

    def mark_collected(
        self, file_id: str, *, object_key: str, source_hash: str, collected_at: str
    ) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """
                UPDATE spec_file
                SET collect_state = %s, object_key = %s, source_hash = %s, collected_at = %s
                WHERE id = %s
                """,
                (str(CollectState.COLLECTED), object_key, source_hash, collected_at, file_id),
            )

    def _flag(self, spec_id: str, file_ids: list[str], column: str, value: bool) -> int:
        if not file_ids:
            return 0
        #: 컬럼 이름은 «우리가» 정한 둘 중 하나다. 값만 파라미터로 넘긴다.
        assert column in ("selected", "excluded")
        with self._pool.connection() as conn:
            cursor = conn.execute(
                f"UPDATE spec_file SET {column} = %s WHERE spec_id = %s AND id = ANY(%s)",  # noqa: S608
                (value, spec_id, list(file_ids)),
            )
        return cursor.rowcount


# ── 행 → 도메인 ──────────────────────────────────────────────────────
def _connection_of(row: dict) -> Connection:
    return Connection(
        id=row["id"],
        name=row["name"],
        kind=ConnectionKind(row["kind"]),
        root_path=row["root_path"],
        state=ConnectionState(row["state"]),
        message=row["message"],
        checked_at=row["checked_at"],
    )


def _spec_of(row: dict) -> Spec:
    options = row.get("options") or {}
    return Spec(
        id=row["id"],
        name=row["name"],
        connection_id=row["connection_id"],
        options=SpecOptions(include_archives=bool(options.get("include_archives", False))),
        state=SpecState(row["state"]),
        created_at=row["created_at"],
    )


def _scan_of(row: dict) -> Scan:
    summary = row.get("summary") or {}
    return Scan(
        id=row["id"],
        connection_id=row["connection_id"],
        spec_id=row["spec_id"],
        state=ScanState(row["state"]),
        summary=ScanSummary(
            files=int(summary.get("files", 0)),
            total_bytes=int(summary.get("total_bytes", 0)),
            unreadable=tuple(summary.get("unreadable", ())),
        ),
        error=row["error"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
    )


def _spec_file_of(row: dict) -> SpecFile:
    return SpecFile(
        id=row["id"],
        spec_id=row["spec_id"],
        file=ScannedFile(
            path=row["path"],
            name=row["name"],
            ext=row["ext"],
            size_bytes=int(row["size_bytes"]),
            modified_at=row["modified_at"],
        ),
        selected=row["selected"],
        excluded=row["excluded"],
        collect_state=CollectState(row["collect_state"]),
        object_key=row["object_key"],
        source_hash=row["source_hash"],
        collected_at=row["collected_at"],
    )


__all__ = ["SCHEMA_SQL", "PostgresSpecStore"]
