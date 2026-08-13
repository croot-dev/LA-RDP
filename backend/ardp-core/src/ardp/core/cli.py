"""컴포넌트마다 «손으로 불러 보는» 진입점의 뼈대.

── 왜 컴포넌트마다 `__main__.py` 를 두는가 ─────────────────────────
「import 된다」와 「동작한다」는 다른 문장이다. 계약 테스트는 앞엣것까지만 본다.
개발 중에 「이 구현체가 실제로 도는가」를 확인하려면 손으로 부를 자리가 필요하고,
그 자리가 없으면 사람들은 파이썬 셸에 붙여 넣는 임시 스크립트를 만든다 —
그 스크립트는 공유되지 않고, 다음 사람은 처음부터 다시 만든다.

**모듈별 venv 에서 돌리면 한 겹 더 확인된다.**

    UV_PROJECT_ENVIRONMENT=backend/ardp-governance/.venv \\
      uv run --package ardp-governance python -m ardp.governance demo

이러면 「자기가 선언한 의존성만으로 실제로 도는가」까지 답한다.

── 왜 `[project.scripts]` 는 주지 않는가 ───────────────────────────
설치되는 실행 파일을 라이브러리에 달면 언젠가 누군가 운영에서 그것을 돌린다.
`python -m` 은 사람이 «의도해야» 도달하므로 그 사고가 나지 않는다.
설치되는 명령은 실제로 서비스로 뜨는 것에만 준다.

── 명령을 둘로 고정하는 이유 ───────────────────────────────────────
    doctor  내가 «설 수 있는가» — 의존하는 것들에 하나씩 닿아 본다
    demo    대표 동작을 한 번 — 눈으로 보고 「맞다/틀리다」를 말할 수 있게

컴포넌트마다 이름이 다르면 여섯 개를 각각 외워야 한다. 같으면 하나만 안다.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Mapping
from pathlib import Path

Command = Callable[[], int]


def environment(component: str) -> str:
    """**어느 환경이 답했는지**를 한 줄로. 이것이 없으면 결과를 못 믿는다.

    루트 venv 에는 여섯 모듈이 전부 깔려 있다. 거기서 돌리면 형제가 깔아 둔
    패키지 덕에 도는 것을 「자기 힘으로 선다」로 읽게 된다 — 모듈별 venv 를
    만든 이유였던 바로 그 함정이다.

    그래서 «자기 자리»(`backend/<모듈>/.venv`)에서 돌았는지 표시한다.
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
