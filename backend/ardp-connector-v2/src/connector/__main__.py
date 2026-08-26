"""손으로 불러 볼 자리.

python -m connector migrate    스키마를 적용하고 끝낸다
python -m connector serve      서비스를 띄운다
"""

from __future__ import annotations

import asyncio
import sys

from connector.config import get_settings
from connector.db import create_pool
from connector.migrate import apply_all


async def _migrate() -> int:
    settings = get_settings()
    pool = await create_pool(settings)
    try:
        applied = await apply_all(pool)
    finally:
        await pool.close()

    if not applied:
        print("  이미 최신입니다. 적용할 마이그레이션이 없습니다.")
    for name in applied:
        print(f"  적용  {name}")
    return 0


def _serve() -> int:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "connector.api.app:create_app",
        factory=True,
        host="0.0.0.0",  # noqa: S104 — 컨테이너 안이다
        port=settings.port,
        log_level=settings.log_level.lower(),
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    # Windows 콘솔은 기본이 cp949 라 한국어 출력이 깨진다.
    # 컨테이너(UTF-8)에서는 아무 일도 안 일어난다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:] if argv is None else argv
    command = args[0] if args else ""

    if command == "migrate":
        return asyncio.run(_migrate())
    if command == "serve":
        return _serve()

    print("사용법: python -m connector {migrate|serve}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
