"""OpenAPI 를 파일로 낸다. **손으로 유지하지 않는다** — 코드에서 나온다."""

from __future__ import annotations

import json
from pathlib import Path

from connector.api.app import create_app
from connector.config import Settings

OUT = Path(__file__).resolve().parents[1] / "docs" / "contract" / "openapi.json"


def main() -> int:
    # DB 에 안 붙는다 — 스펙만 뽑는다.
    settings = Settings(pg_dsn="postgresql://u:p@localhost:5432/db")
    spec = create_app(settings).openapi()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  {OUT.relative_to(Path.cwd())}  경로 {len(spec['paths'])}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
