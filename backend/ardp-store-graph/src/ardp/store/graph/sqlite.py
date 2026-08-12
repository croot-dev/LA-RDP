"""graph.sqlite — GraphStorePort 의 한 구현. **간선 테이블 하나로 만든 그래프.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

포트가 요구하는 것은 `put_edges` 와 `neighbors` 둘이다. 간선 테이블에
반복 조인을 걸면 둘 다 정확히 만족한다. TypeDB 가 주는 것(추론·타입 계층)은
이 계약에 없으므로, 지금 조합에서 잃는 것도 없다.

깊이 탐색을 «파이썬에서» 도는 것은 의도적이다. 재귀 CTE 로 밀어 넣으면
SQLite 방언이 코드에 들어오고, 그러면 이 구현이 다른 관계형 백엔드로
옮겨갈 때 다시 쓰이지 못한다.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from ardp.autoconfigure import conditional_on_property

SCHEMA = """
CREATE TABLE IF NOT EXISTS edge (
    relation_id   TEXT PRIMARY KEY,
    kind          TEXT NOT NULL,
    source_entity TEXT NOT NULL,
    target_entity TEXT NOT NULL,
    confidence    REAL DEFAULT 0,
    chunk_ids     TEXT DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS edge_source ON edge (source_entity);
CREATE INDEX IF NOT EXISTS edge_target ON edge (target_entity);
"""


class SqliteGraphStore:
    name = "sqlite"

    def __init__(self, path: Path, max_depth: int) -> None:
        self._max_depth = max_depth
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def put_edges(self, edges: list[Any]) -> int:
        rows = [
            (
                str(e.get("relation_id", "")),
                str(e.get("kind", "")),
                str(e.get("source_entity", "")),
                str(e.get("target_entity", "")),
                float(e.get("confidence", 0.0)),
                json.dumps(list(e.get("chunk_ids", ())), ensure_ascii=False),
            )
            for e in edges
        ]
        self._conn.executemany(
            "INSERT INTO edge (relation_id, kind, source_entity, target_entity, "
            "confidence, chunk_ids) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(relation_id) DO UPDATE SET "
            "confidence=excluded.confidence, chunk_ids=excluded.chunk_ids",
            rows,
        )
        self._conn.commit()
        return len(rows)

    def neighbors(self, node_id: str, depth: int = 1) -> list[dict[str, Any]]:
        frontier, seen, found = {node_id}, {node_id}, []
        for _ in range(min(depth, self._max_depth)):
            if not frontier:
                break
            placeholders = ", ".join("?" for _ in frontier)
            cursor = self._conn.execute(
                "SELECT * FROM edge WHERE source_entity IN "
                f"({placeholders}) OR target_entity IN ({placeholders})",
                [*frontier, *frontier],
            )
            nxt: set[str] = set()
            for row in cursor.fetchall():
                found.append(dict(row))
                nxt |= {row["source_entity"], row["target_entity"]}
            frontier = nxt - seen
            seen |= nxt
        return found


@conditional_on_property("stores.graph.binding", having_value="sqlite")
def autoconfigure(props: dict[str, Any]) -> SqliteGraphStore:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return SqliteGraphStore(
        path=Path(str(props.get("path", ".ardp/graph.sqlite3"))),
        max_depth=int(props.get("max_depth", 4)),
    )
