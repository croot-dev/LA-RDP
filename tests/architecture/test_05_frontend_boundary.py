"""3단 경계가 유지되는가.

  화면 → BFF → Python API

(a) 화면이 server/ 를 import 하지 않는다
(b) 프론트 어디에서도 워크플로우 엔진을 직접 부르지 않는다
(c) Drizzle 이 ardp_ui 스키마 밖으로 나가지 않는다
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "frontend" / "apps" / "web" / "src"
UI_DIRS = ("app/(ui)", "features", "components")

SERVER_IMPORT = re.compile(r"""from\s+["'][^"']*\bserver/""")
ENGINE_CALL = re.compile(r"""["'`]/(dagster|airflow)\b""")
DIRECT_DB = re.compile(r"\b(postgres://|drizzle-orm|s3://)")
FOREIGN_SCHEMA = re.compile(r"""pgSchema\(\s*["'](?!ardp_ui)""")


def files(*roots: str):
    for r in roots:
        base = WEB / r
        if not base.exists():
            continue
        for p in base.rglob("*.ts*"):
            if "node_modules" not in p.parts:
                yield p


def test_ui_does_not_reach_into_server() -> None:
    offenders = [
        f"{p.relative_to(REPO)}:{i}"
        for p in files(*UI_DIRS)
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if SERVER_IMPORT.search(line) or DIRECT_DB.search(line)
    ]
    assert not offenders, "화면은 server/ 와 DB 를 모른다:\n" + "\n".join(offenders)


def test_frontend_does_not_call_the_engine() -> None:
    offenders = [
        f"{p.relative_to(REPO)}:{i}"
        for p in files("app", "features", "server")
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if ENGINE_CALL.search(line)
    ]
    assert not offenders, (
        "실행 상태는 /api/v1/runs 로 묻는다 — 엔진을 직접 부르지 않는다:\n" + "\n".join(offenders)
    )


def test_drizzle_owns_only_the_ui_schema() -> None:
    offenders = [
        f"{p.relative_to(REPO)}:{i}"
        for p in files("server")
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if FOREIGN_SCHEMA.search(line)
    ]
    assert not offenders, "Drizzle 은 ardp_ui 스키마만 소유한다:\n" + "\n".join(offenders)
