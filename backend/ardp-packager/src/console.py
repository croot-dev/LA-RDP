"""패키저 CLI의 명령 선택과 진단 결과 출력을 처리한다.

컴포넌트마다 이 모듈을 따로 둔다. 형제 컴포넌트 없이 빌드하고 실행할 수 있어야 하기
때문이다(루트 `CLAUDE.md`).
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from pathlib import Path

Command = Callable[[], int]


def environment(component: str) -> str:
    """현재 가상환경의 경로와 패키저 전용 환경 여부를 반환한다.

    공유 환경에는 다른 컴포넌트의 의존성도 설치되어 있어, 선언하지 않은 의존성이
    있어도 실행에 성공한다.
    """
    prefix = Path(sys.prefix)
    own = prefix.parent.name == component and prefix.name == ".venv"
    return f"{prefix}  {'[자기 환경]' if own else '[공유 환경 — 형제 패키지가 섞여 있다]'}"


def line(label: str, detail: object, ok: bool | None = None) -> None:
    """doctor의 점검 항목별로 상태와 세부 결과를 한 줄씩 출력한다."""
    mark = "  " if ok is None else ("ok" if ok else "!!")
    print(f"  {mark} {label:22} {detail}")


def run(component: str, commands: Mapping[str, Command], argv: list[str] | None = None) -> int:
    """요청한 명령을 실행한다. 등록되지 않은 명령이면 사용 가능한 명령을 안내한다."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = list(argv if argv is not None else sys.argv[1:])
    name = args[0] if args else "doctor"

    handler = commands.get(name)
    if handler is None:
        known = " | ".join(sorted(commands))
        print(f"{component}: 알 수 없는 명령 {name!r} — {known}", file=sys.stderr)
        return 2

    print(f"[{component}] {name}")
    print(f"  env  {environment(component)}")
    return handler()


__all__ = ["Command", "environment", "line", "run"]
