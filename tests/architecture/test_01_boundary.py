"""규칙 1 — ardp-core 는 인프라를 모른다.

의존 방향:  app → core → ports ← 구현 모듈   (autoconfigure 가 연결)
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CORE = REPO / "backend" / "ardp-core"

FORBIDDEN = {
    "fastapi", "starlette", "uvicorn",
    "psycopg", "sqlalchemy", "asyncpg", "pgvector", "pymilvus", "qdrant_client",
    "boto3", "botocore", "minio", "seaweedfs",
    "kubernetes",
    "dagster", "dagster_graphql",
    "onnxruntime", "tokenizers",
    "yaml",
}


def top_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_core_does_not_import_infrastructure() -> None:
    offenders = [
        f"{p.relative_to(REPO)} → {sorted(top_level_imports(p) & FORBIDDEN)}"
        for p in CORE.rglob("*.py")
        if top_level_imports(p) & FORBIDDEN
    ]
    assert not offenders, "ardp-core 가 인프라를 직접 import 한다:\n" + "\n".join(offenders)
