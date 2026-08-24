"""규칙 11 — **계약에 있는 기능은 단위 테스트에도 있다.**

`contracts/interface.md` 가 인터페이스를 하나 선언하면, 그것을 구현하는 컴포넌트의
`tests/unit/test_<컴포넌트>.py` 에 **그 기능 ID(`CN-IF-00x`)를 이름에 담은 테스트**가
있어야 한다.

── 왜 「이름에 담는다」인가 ─────────────────────────────────────────
계약 → 지시서 → `plan.md` → `result.md` → 테스트 는 다섯 문서다. 이것을 잇는 것이
**하나의 문자열**이면 `grep cn_if_003` 한 번으로 전 구간이 나온다. 표를 손으로
맞춰 두는 방식은 표가 낡는 순간 조용히 거짓이 된다 — 그리고 표가 낡았다는 것은
아무도 모른다.

── 이 검사가 «못» 하는 것 ───────────────────────────────────────────
**테스트가 옳은지는 안 본다.** 이름이 있는지만 본다. 그러므로 이것은
「계약 하나가 통째로 잊혔다」를 잡는 그물이지 품질 검사가 아니다.
`xfail` 이 붙어 있어도 통과한다 — 미구현을 «선언»한 것은 잊은 것과 다르다.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
INTERFACE = REPO / "contracts" / "interface.md"
UNIT = REPO / "tests" / "unit"

# 파이썬 컴포넌트만 본다. `portal` 은 TypeScript 라 pytest 에 자리가 없다 —
# 프론트 쪽 짝은 규칙 4(`test_05_frontend_boundary`)와 프론트 테스트가 본다.
PYTHON_COMPONENTS = {
    "ardp-connector",
    "ardp-app-api",
    "ardp-app-orchestrator",
    "ardp-governance",
    "ardp-packager",
    "ardp-core",
}

# 「아직 안 정했다」로 명시된 것은 요구하지 않는다. 다만 **빈 칸은 예외가 아니다** —
# 예외가 되려면 문서에 그렇게 «적혀» 있어야 한다.
UNDECIDED = ("미정", "승격 전")


def _interface_rows() -> list[tuple[str, str, str]]:
    """(컴포넌트, IF-ID, 작업 ID 칸) — `interface.md` 의 「인터페이스 목록」 표에서."""
    text = INTERFACE.read_text(encoding="utf-8")
    rows: list[tuple[str, str, str]] = []
    component = ""
    in_table = False
    for line in text.split("\n"):
        heading = re.match(r"^## \d+\. `(ardp-[\w-]+)` — 인터페이스 목록", line)
        if heading:
            component, in_table = heading.group(1), False
            continue
        if line.startswith("## "):  # 다음 절로 넘어갔다
            component, in_table = "", False
            continue
        # 「목록」 표의 머리만 연다. §3 의 추적표(머리에 「구획」이 없다)는 여기서
        # 다시 세지 않는다 — 같은 IF-ID 가 두 번 잡히면 실패 하나가 둘로 보인다.
        if component and line.startswith("| IF-ID |"):
            in_table = "구획" in line
            continue
        if not (component and in_table) or not line.startswith("| `"):
            continue
        cells = [c.strip() for c in line.split("|")[1:-1]]
        m = re.match(r"^`([A-Z]{2}-IF-\d{3})`$", cells[0])
        if m:
            rows.append((component, m.group(1), cells[-1]))
    return rows


def _test_names(component: str) -> set[str]:
    path = UNIT / f"test_{component.replace('-', '_')}.py"
    if not path.exists():
        return set()
    return set(
        re.findall(r"^def (test_\w+)", path.read_text(encoding="utf-8"), re.MULTILINE)
    )


ROWS = _interface_rows()


def test_the_interface_document_actually_declares_something() -> None:
    """**빈 집합 위에서 통과하는 검사는 통과가 아니다** (CLAUDE.md 9장).

    아래 검사는 목록을 순회한다. 목록이 비면 전부 초록이 되고, 그것은
    「계약을 다 지켰다」가 아니라 「표를 못 읽었다」다. 이 리포에서 실제로 두 번 있었다.
    """
    assert ROWS, (
        f"{INTERFACE} 에서 인터페이스 목록 표를 한 줄도 못 읽었다 — "
        "표의 모양이 바뀌었으면 이 파서를 같이 고친다"
    )


@pytest.mark.parametrize(
    ("component", "if_id", "note"),
    ROWS,
    ids=[f"{c}:{i}" for c, i, _ in ROWS],
)
def test_every_declared_interface_has_a_unit_test(
    component: str, if_id: str, note: str
) -> None:
    if component not in PYTHON_COMPONENTS:
        pytest.skip(f"{component} 는 파이썬 컴포넌트가 아니다")
    if any(word in note for word in UNDECIDED):
        pytest.skip(f"{if_id} 는 「{note}」로 명시돼 있다 — 요구하지 않는다")

    needle = if_id.lower().replace("-", "_")  # CN-IF-003 → cn_if_003
    names = _test_names(component)

    assert names, (
        f"규칙 11 — `tests/unit/test_{component.replace('-', '_')}.py` 가 없거나 비어 있다. "
        f"{component} 가 {if_id} 를 구현하는데 단위 테스트가 한 줄도 없다"
    )
    assert any(needle in n for n in names), (
        f"규칙 11 — {if_id} 를 이름에 담은 테스트가 "
        f"`tests/unit/test_{component.replace('-', '_')}.py` 에 없다.\n"
        f"  기대: `def test_{needle}_...` 로 시작하는 함수 하나 이상\n"
        f"  있는 것: {sorted(names)[:5]}{' …' if len(names) > 5 else ''}\n"
        f"  미구현이면 «지우지 말고» xfail(strict=True) 로 선언한다 — "
        f"선언한 미구현과 잊은 계약은 다른 사건이다"
    )
