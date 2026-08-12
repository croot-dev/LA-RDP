"""relational.sqlite — RelationalStorePort 의 한 구현. **서버 없는 관계 저장소.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

포트가 요구하는 것은 «SQL 을 아는 저장소»이지 PostgreSQL 이 아니다.
SQLite 는 그 계약을 만족하고, 인프라를 하나도 요구하지 않는다.
운영에서 잃는 것(동시 쓰기·복제)은 이 조합이 애초에 약속하지 않는 것들이다.

표를 «미리 만들지 않는다». 들어오는 행의 키를 보고 필요한 열을 만든다 —
스키마 마이그레이션이 필요한 순간이 곧 postgres 로 옮길 순간이기 때문이다.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ardp.autoconfigure import conditional_on_property


class SqliteRelationalStore:
    name = "sqlite"

    def __init__(self, path: Path) -> None:
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

    def init(self) -> None:
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.commit()

    def put(self, table: str, rows: list[Any]) -> int:
        if not rows:
            return 0
        columns = sorted({key for row in rows for key in row})
        self._ensure(table, columns)
        placeholders = ", ".join("?" for _ in columns)
        statement = (
            f'INSERT INTO "{table}" ({", ".join(f_(c) for c in columns)}) VALUES ({placeholders})'
        )
        self._conn.executemany(statement, [[_encode(r.get(c)) for c in columns] for r in rows])
        self._conn.commit()
        return len(rows)

    def query(self, statement: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        cursor = self._conn.execute(statement, params or {})
        return [dict(row) for row in cursor.fetchall()]

    def _ensure(self, table: str, columns: list[str]) -> None:
        self._conn.execute(f'CREATE TABLE IF NOT EXISTS "{table}" (_id INTEGER PRIMARY KEY)')
        existing = {r["name"] for r in self.query(f'PRAGMA table_info("{table}")')}
        for column in columns:
            if column not in existing:
                self._conn.execute(f'ALTER TABLE "{table}" ADD COLUMN {f_(column)} TEXT')
        self._conn.commit()


def f_(column: str) -> str:
    return f'"{column}"'


def _encode(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float)):
        return value
    return json.dumps(value, ensure_ascii=False)


@conditional_on_property("stores.relational.binding", having_value="sqlite")
def autoconfigure(props: dict[str, Any]) -> SqliteRelationalStore:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return SqliteRelationalStore(path=Path(str(props.get("path", ".ardp/ardp.sqlite3"))))
