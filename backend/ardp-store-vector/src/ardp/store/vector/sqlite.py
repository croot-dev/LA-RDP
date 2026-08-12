"""vector.sqlite — VectorStorePort 의 한 구현. **인덱스 없는 완전탐색 벡터 저장소.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── 완전탐색이 «구현»으로 인정되는 이유 ─────────────────────────────
포트가 요구하는 것은 `upsert` · `search` · `build_indexes` 셋이다.
완전탐색은 셋을 전부 만족하며, 다만 `build_indexes` 가 할 일이 없다.
수천 건 규모에서는 pgvector 와 결과가 «완전히 같고» 속도만 다르다.

그래서 이 구현으로 검증되는 것은 정확히 검증되어야 할 것이다 —
임베딩 계약(차원·정규화)이 지켜지는가, 검색 결과가 청크로 되짚어지는가.
성능은 pgvector·Milvus 가 답할 질문이고, 그때 이 구현이 «정답 대조군»이 된다.

── dimension 을 «값으로» 들고 있는 이유 ────────────────────────────
파이프라인이 upsert 전에 추출기와 저장소의 차원을 비교한다. 저장소가 자기 차원을
모르면 그 검사가 성립하지 않고, 차원이 어긋난 벡터는 «조용히» 검색 품질만 떨어뜨린다.
"""

from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path
from typing import Any

from ardp.autoconfigure import conditional_on_property

SCHEMA = """
CREATE TABLE IF NOT EXISTS embedding (
    chunk_id      TEXT PRIMARY KEY,
    vector        TEXT NOT NULL,
    dimension     INTEGER NOT NULL,
    normalization TEXT NOT NULL,
    model         TEXT NOT NULL
)
"""


class SqliteVectorStore:
    name = "sqlite"

    def __init__(self, path: Path, dimension: int, metric: str) -> None:
        self.dimension = dimension
        self._metric = metric
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute(SCHEMA)
        self._conn.commit()

    def upsert(self, records: list[Any]) -> int:
        rows = []
        for record in records:
            vector = list(record.get("vector", ()))
            if len(vector) != self.dimension:
                raise VectorDimensionMismatch(
                    f"{record.get('chunk_id')}: {len(vector)} 차원이 들어왔다 "
                    f"(저장소 계약 {self.dimension}). 기존 벡터와 섞이면 검색이 조용히 망가진다"
                )
            rows.append(
                (
                    str(record.get("chunk_id", "")),
                    json.dumps(vector),
                    self.dimension,
                    str(record.get("normalization", "")),
                    str(record.get("model", "")),
                )
            )
        self._conn.executemany(
            "INSERT INTO embedding (chunk_id, vector, dimension, normalization, model) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT(chunk_id) DO UPDATE SET "
            "vector=excluded.vector, dimension=excluded.dimension, "
            "normalization=excluded.normalization, model=excluded.model",
            rows,
        )
        self._conn.commit()
        return len(rows)

    def search(self, embedding: list[float], limit: int = 10) -> list[dict[str, Any]]:
        scored = [
            {"chunk_id": row["chunk_id"], "score": _cosine(embedding, json.loads(row["vector"]))}
            for row in self._conn.execute("SELECT chunk_id, vector FROM embedding")
        ]
        scored.sort(key=lambda r: r["score"], reverse=True)
        return scored[:limit]

    def build_indexes(self) -> None:
        """완전탐색에는 인덱스가 없다. **아무 일도 하지 않는 것이 정직한 구현이다.**"""
        return None

    def count(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM embedding").fetchone()[0])


class VectorDimensionMismatch(RuntimeError):
    """선언된 임베딩 계약과 실제 벡터가 다르다."""


def _cosine(left: list[float], right: list[float]) -> float:
    # strict=True — 길이가 다르면 «조용히» 짧은 쪽에서 멈춘다. 차원 불일치를 숨기는 셈이다.
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    ln = math.sqrt(sum(a * a for a in left)) or 1.0
    rn = math.sqrt(sum(b * b for b in right)) or 1.0
    return round(dot / (ln * rn), 6)


@conditional_on_property("stores.vector.binding", having_value="sqlite")
def autoconfigure(props: dict[str, Any]) -> SqliteVectorStore:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return SqliteVectorStore(
        path=Path(str(props.get("path", ".ardp/vector.sqlite3"))),
        dimension=int(props.get("dimension", 384)),
        metric=str(props.get("distance_metric", "cosine")),
    )
