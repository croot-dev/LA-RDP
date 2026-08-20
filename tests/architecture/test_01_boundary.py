"""규칙 1 — ardp-core 는 인프라를 모른다.

의존 방향:  app → core → ports ← 구현 모듈   (`.env` 를 읽는 곳이 연결)
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CORE = REPO / "backend" / "ardp-core"

#: 스캔에서 빼는 디렉터리. **남의 코드를 우리 규칙으로 검사하지 않는다.**
#:
#: `make install-modules` 가 `backend/<모듈>/.venv` 를 만든다. 그 안의
#: site-packages 를 같이 훑으면 click 이 `os.environ` 을 읽는다는 이유로
#: 우리 규칙이 깨진다 — 규칙이 «남의 사정»으로 흔들리면 아무도 믿지 않게 된다.
EXCLUDED_DIRS = {".venv", "site-packages", "__pycache__", "node_modules", ".next"}


def python_sources(root: Path):
    """`root` 아래 **우리가 쓴** 파이썬 파일만."""
    for path in root.rglob("*.py"):
        if not (EXCLUDED_DIRS & set(path.parts)):
            yield path


FORBIDDEN = {
    "fastapi",
    "starlette",
    "uvicorn",
    "psycopg",
    "sqlalchemy",
    "asyncpg",
    "pgvector",
    "pymilvus",
    "qdrant_client",
    "boto3",
    "botocore",
    "minio",
    "seaweedfs",
    "kubernetes",
    "dagster",
    "dagster_graphql",
    "onnxruntime",
    "tokenizers",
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
        for p in python_sources(CORE)
        if top_level_imports(p) & FORBIDDEN
    ]
    assert not offenders, "ardp-core 가 인프라를 직접 import 한다:\n" + "\n".join(offenders)
