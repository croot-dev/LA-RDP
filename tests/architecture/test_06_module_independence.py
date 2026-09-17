"""규칙 4 — 모듈은 형제 모듈을 모른다.

«따로 빌드되고 따로 떼어낼 수 있어야» 한다.

  (a) 모듈 A 가 모듈 B 를 import 하지 않는다 — 경계를 넘는 호출은 전부 HTTP 다
  (b) 버전은 부모에서만 고정한다 — 모듈 pyproject 에 버전 핀이 없다

── 무엇이 사라졌는가 (ADR 0004) ─────────────────────────────────────
예전에는 모듈 목록을 `component.yaml` 로 찾고, 「모듈마다 자기 기본값
`resources/application.yaml` 을 갖는다」와 「구현이 둘 이상이면 extra 로 나눈다」를
같이 검사했다. 조건부 조립이 사라지면서 셋 다 근거를 잃었다.

특히 «모듈 로컬 기본값»은 이제 **금지**다 — 설정의 소스는 루트 `.env` 하나이고
`test_02_config` 가 그것을 검사한다. 두 테스트가 서로 반대를 요구하고 있었는데,
`component.yaml` 이 전부 지워져 이 파일이 «빈 집합 위에서» 통과하는 바람에
그 모순이 드러나지 않았다. 목록의 출처를 pyproject 로 바꾼 이유가 그것이다.
"""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path

from tests.architecture.test_01_boundary import MODULES, python_sources

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

#: 컴포넌트 목록은 `test_01` 이 갖는다 — 출처가 둘이면 갈린다.

#: 규칙 9 로 소스 루트가 전원 `src` 다. 그래서 형제를 «이름»으로는 못 잡고,
#: 형제 import 가 취할 수 있는 모양 둘을 대신 본다 — `SOURCE_ROOT` · `OUTSIDE`.

#: 절대경로로 소스 루트를 부르는 것. **자기 자신이어도 안 된다** — 루트 `.venv`
#: 에서 `src` 는 여럿 중 하나로만 해석되므로 어느 컴포넌트인지 알 수 없다.
SOURCE_ROOT = "src"

#: 워크스페이스 «밖» 컴포넌트의 import 이름. `MODULES` 가 훑지 않으므로
#: 이름으로 따로 적는다 — 이것을 부르는 것도 형제 import 다.
#: `ardp-extractor` 는 2026-09-17 부터 소스 루트가 `src` 라 `SOURCE_ROOT` 규칙이 잡는다 (옛 `pipeline`).
OUTSIDE = {"connector": "ardp-connector"}

VERSION_PIN = re.compile(r"[<>=~!]=?\s*\d")


def imports_of(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module)
    return out


def test_the_module_list_is_not_empty() -> None:
    """**빈 목록 위에서 통과하는 검사는 통과가 아니다.**

    이 파일이 오래 그 상태였다. 목록의 출처가 사라져도 테스트는 초록이었다.
    """
    assert len(MODULES) >= 2, f"모듈을 찾지 못했다 — 목록의 출처를 확인한다: {sorted(MODULES)}"


def test_modules_do_not_import_siblings() -> None:
    """규칙 2 — 형제를 import 하지 않는다. 경계를 넘는 호출은 전부 HTTP 다."""
    offenders: list[str] = []
    for name, root in MODULES.items():
        for path in python_sources(root):
            bad: list[str] = []
            for imported in imports_of(path):
                head = imported.split(".")[0]
                if head == SOURCE_ROOT:
                    bad.append(f"{imported} (절대경로 — `from .` 으로 부른다)")
                elif head in OUTSIDE and OUTSIDE[head] != name:
                    bad.append(f"{imported} (형제 {OUTSIDE[head]})")
            if bad:
                offenders.append(f"{path.relative_to(REPO)} → {sorted(bad)}")
    assert not offenders, (
        "형제를 import 하거나 소스 루트를 절대경로로 부른다 — 경계를 넘는 호출은 전부 HTTP 다:\n"
        + "\n".join(offenders)
    )


def test_versions_are_pinned_only_by_the_parent() -> None:
    """dependencyManagement — 모듈은 «무엇을» 쓰는지만 적는다.

    모듈마다 버전을 박으면 같은 라이브러리가 모듈마다 다르게 고정되고, 그 어긋남은
    두 모듈이 같은 객체를 주고받을 때(«직렬화는 됐는데 필드가 없다») 드러난다.
    """
    offenders: list[str] = []
    for name, root in MODULES.items():
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        for dep in pyproject["project"].get("dependencies", []):
            if VERSION_PIN.search(dep):
                offenders.append(f"{name}: {dep}")
    assert not offenders, (
        "버전은 부모 pyproject 의 constraint-dependencies 에서만 고정한다:\n" + "\n".join(offenders)
    )
