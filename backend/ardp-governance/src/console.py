"""운영 명령(`doctor` 등)의 출력과 명령 선택.

컴포넌트마다 한 벌씩 두는 복사본. 형제 없이 단독 빌드·기동하기 위함이며, 공유 계층은
바뀔 때마다 전 컴포넌트 재배포가 필요하기 때문(CLAUDE.md 0장 · 규칙 8).
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from pathlib import Path

Command = Callable[[], int]


def environment(component: str) -> str:
    """실행 중인 venv 와 `[자기 환경]` · `[공유 환경]` 구분 한 줄.

    루트 venv 에는 모든 컴포넌트가 설치되어 있음. 거기서 통과하면 형제가 설치한
    패키지 덕일 수 있어 배포 가능 여부 판단 불가(CLAUDE.md 6장).
    """
    prefix = Path(sys.prefix)
    own = prefix.parent.name == component and prefix.name == ".venv"
    return f"{prefix}  {'[자기 환경]' if own else '[공유 환경 — 형제 패키지가 섞여 있다]'}"


def line(label: str, detail: object, ok: bool | None = None) -> None:
    """`doctor` 출력 한 줄. `ok` 가 `None` 이면 정보 표시, 거짓이면 `!!`.

    항목별로 출력해야 함. 실패를 한 줄로 묶으면 어느 설정이 원인인지 알 수 없기 때문.
    """
    mark = "  " if ok is None else ("ok" if ok else "!!")
    print(f"  {mark} {label:22} {detail}")


def run(component: str, commands: Mapping[str, Command], argv: list[str] | None = None) -> int:
    """명령 하나 실행. 미지정 시 `doctor`, 없는 명령이면 가능한 명령을 출력하고 2 반환."""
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
