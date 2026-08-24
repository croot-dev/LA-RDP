"""`python -m ardp.core` — 여섯이 «공유하는 것»이 온전한가.

core 는 서비스가 아니다. 그래서 여기서 확인하는 것은 연결이 아니라
**나머지 다섯이 물려받는 뼈대 자체**다 — 그것이 깨지면 다섯 개의 `doctor` 가
전부 같은 이유로 죽는다.

    doctor  뼈대(`cli`)와 로깅(`log`)이 도는가 · core 가 인프라를 모르는가
    demo    로그 한 줄이 실제로 어떻게 보이는가

**인프라를 부르지 않는다.** core 가 닿을 바깥이 없는 것이 core 의 정의다 —
그래서 이 명령은 `.env` 도 DB 도 없는 곳에서 돈다.
"""

from __future__ import annotations

import importlib
from pathlib import Path

from ardp.core import log
from ardp.core.cli import line, run

#: core 에 들어오면 안 되는 것. 규칙 1 을 «자기 자신도» 확인한다 —
#: `make check` 없이 여기서 바로 보이는 편이 낫다.
INFRA = ("boto3", "psycopg", "fastapi", "dagster", "sqlalchemy", "httpx")


def doctor() -> int:
    ok = True

    #: (1) doctor/demo 뼈대. 여섯 컴포넌트의 진입점이 전부 이것을 부른다 (ADR 0010).
    try:
        importlib.import_module("ardp.core.cli")
        line("공용 뼈대", "cli.run — doctor·demo 를 붙일 자리", True)
    except Exception as exc:  # noqa: BLE001
        line("공용 뼈대", f"{type(exc).__name__}: {exc}", False)
        ok = False

    #: (2) 로깅. **모르는 레벨에 죽지 않는 것**까지가 계약이다 (ADR 0011 §2).
    try:
        log.configure("ardp-core", "없는레벨")
        line("로깅", f"형식 고정 · 모르는 레벨은 {log.LEVELS[1]} 로", True)
    except Exception as exc:  # noqa: BLE001
        line("로깅", f"{type(exc).__name__}: {exc}", False)
        ok = False

    #: (3) 규칙 1. core 가 인프라를 알면 여섯이 전부 그것을 물려받는다.
    here = Path(__file__).parent
    leaked = sorted(
        name
        for name in INFRA
        for src in here.glob("*.py")
        if f"import {name}" in src.read_text(encoding="utf-8")
    )
    line("인프라 무지", leaked or "인프라를 하나도 모른다", not leaked)
    ok = ok and not leaked

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def demo() -> int:
    """**여섯의 로그가 한 곳에 모였을 때 어떻게 보이는가.**

    형식이 갈리면 모아 놓고 못 읽는다 — core 가 로깅을 갖는 이유가 이 한 장이다.
    """
    for component, message in (
        ("ardp-connector", "ingest: 237건 시작 job=7"),
        ("ardp-extractor", "제출 실패 file=128374 ConnectError"),
        ("ardp-governance", "판정 DENY subject=spec:41 policy=v3"),
    ):
        log.configure(component).info(message)
    print()
    print("  왼쪽에서 세 번째 열이 «누가 냈는가»다. 폭이 고정이라 눈이 열을 따라간다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-core", {"doctor": doctor, "demo": demo}))
