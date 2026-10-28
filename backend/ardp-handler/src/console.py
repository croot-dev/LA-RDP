"""`doctor`·`demo` 의 뼈대 — **이 컴포넌트가 자기 것으로 갖는다.**

`ardp-core` 를 지우면서 여섯이 공유하던 40줄이 컴포넌트마다 한 벌씩 들어왔다.
같은 코드가 넷이 되는 대가로 「형제가 하나도 없어도 자기 혼자 빌드되고 뜬다」를
산다 (CLAUDE.md 0장). 공유하고 싶어지면 그것은 core 를 되살리자는 말이고,
core 가 바뀌면 여섯이 전부 재배포된다 — 그 대가가 더 크다 (ADR 0011).

명령 이름을 둘로 고정하는 이유는 그대로다.

    doctor  내가 «설 수 있는가» — 의존하는 것들에 하나씩 닿아 본다
    demo    대표 동작을 한 번 — 눈으로 보고 「맞다/틀리다」를 말할 수 있게

컴포넌트마다 이름이 다르면 사람이 여러 개를 외워야 한다. 같으면 하나만 안다.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from pathlib import Path

Command = Callable[[], int]


def environment(component: str) -> str:
    """**어느 환경이 답했는지**를 한 줄로. 이것이 없으면 결과를 못 믿는다.

    루트 venv 에는 모듈이 전부 깔려 있다. 거기서 돌리면 형제가 깔아 둔 패키지
    덕에 도는 것을 「자기 힘으로 선다」로 읽게 된다 — 모듈별 venv 를 만든
    이유였던 바로 그 함정이다 (ADR 0006).
    """
    prefix = Path(sys.prefix)
    own = prefix.parent.name == component and prefix.name == ".venv"
    return f"{prefix}  {'[자기 환경]' if own else '[공유 환경 — 형제 패키지가 섞여 있다]'}"


def line(label: str, detail: object, ok: bool | None = None) -> None:
    """`doctor` 의 한 줄. **무엇이 안 되는지 개별로 말한다.**

    「연결 실패」 하나로 끝내면 셋 중 무엇이 문제인지 몰라 설정을 세 번 고치게 된다.
    """
    mark = "  " if ok is None else ("ok" if ok else "!!")
    print(f"  {mark} {label:22} {detail}")


def run(component: str, commands: Mapping[str, Command], argv: list[str] | None = None) -> int:
    """명령 하나를 고른다. 없는 명령은 «가능한 것»을 같이 말한다."""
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
