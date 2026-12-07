"""`doctor` · `demo` 명령의 공통 구조.

컴포넌트마다 한 벌씩 보유. 형제 컴포넌트 없이 단독으로 빌드·기동해야 하기 때문
(CLAUDE.md 0장). 공유 계층으로 묶으면 변경 한 번에 전 컴포넌트 재배포 필요.

    doctor  의존 대상(설정 · DB · 스토리지 · 형제 주소)에 하나씩 접속해 기동 가능 여부 점검
    demo    대표 동작 1건 실행. 결과를 눈으로 보고 맞고 틀림을 판단

명령 이름은 전 컴포넌트 공통. 컴포넌트마다 다른 명령을 외우지 않게 하기 위함.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from pathlib import Path

Command = Callable[[], int]


def environment(component: str) -> str:
    """명령을 실행한 venv 경로와 `[자기 환경]` · `[공유 환경]` 구분.

    루트 venv 에는 전 컴포넌트 패키지가 설치되어 있음. 거기서 통과한 결과는 형제가
    설치한 패키지 덕분일 수 있어 독립 빌드의 근거가 되지 못함(CLAUDE.md 6장).
    """
    prefix = Path(sys.prefix)
    own = prefix.parent.name == component and prefix.name == ".venv"
    return f"{prefix}  {'[자기 환경]' if own else '[공유 환경 — 형제 패키지가 섞여 있다]'}"


def line(label: str, detail: object, ok: bool | None = None) -> None:
    """`doctor` 출력 한 줄.

    의존 대상마다 한 줄씩 출력. 한 줄로 뭉치면 어느 대상이 실패했는지 식별 불가.

    Args:
        label: 점검 항목 이름.
        detail: 결과 설명.
        ok: `True` 는 `ok`, `False` 는 `!!`, `None` 은 판정 없는 정보 행.
    """
    mark = "  " if ok is None else ("ok" if ok else "!!")
    print(f"  {mark} {label:22} {detail}")


def run(component: str, commands: Mapping[str, Command], argv: list[str] | None = None) -> int:
    """첫 인자로 고른 명령 실행. 미지정 시 `doctor`.

    없는 명령이면 가능한 명령 목록을 stderr 로 출력하고 2 반환.
    """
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
