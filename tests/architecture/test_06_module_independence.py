"""규칙 4 — 모듈은 형제 모듈을 모른다.

Spring Boot 의 라이브러리 모듈처럼 «따로 빌드되고 따로 떼어낼 수 있어야» 한다.

  (a) 구현 모듈 A 가 구현 모듈 B 를 import 하지 않는다
  (b) 각 모듈이 자기 pyproject.toml 과 기본값 리소스를 갖는다
  (c) 구현이 둘 이상이면 그 라이브러리는 반드시 extra 에 있다
  (d) 버전은 부모에서만 고정한다 — 모듈 pyproject 에 버전 핀이 없다
"""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

MODULES = {p.parent.name: p.parent for p in BACKEND.glob("ardp-*/component.yaml")}
PACKAGES = {
    yaml.safe_load((r / "component.yaml").read_text(encoding="utf-8"))["package"]: n
    for n, r in MODULES.items()
}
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


def test_modules_do_not_import_siblings() -> None:
    offenders: list[str] = []
    for name, root in MODULES.items():
        for path in root.rglob("*.py"):
            siblings = {
                mod
                for imported in imports_of(path)
                for mod, owner in PACKAGES.items()
                if imported.startswith(mod) and owner != name
            }
            if siblings:
                offenders.append(f"{path.relative_to(REPO)} → {sorted(siblings)}")
    assert not offenders, (
        "모듈이 형제를 import 한다 — 계약은 ardp.core.ports 로만 만난다:\n" + "\n".join(offenders)
    )


def test_every_module_ships_its_own_defaults() -> None:
    missing = [
        n for n, r in MODULES.items()
        if not list(r.glob("src/**/resources/application.yaml"))
    ]
    assert not missing, f"기본값 리소스가 없는 모듈: {missing}"


def test_implementation_deps_live_in_extras() -> None:
    offenders: list[str] = []
    for name, root in MODULES.items():
        spec = yaml.safe_load((root / "component.yaml").read_text(encoding="utf-8"))
        impls = spec.get("implementations", {})
        if len(impls) < 2:
            continue
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        extras = pyproject["project"].get("optional-dependencies", {})
        for impl, meta in impls.items():
            if meta["extra"] not in extras:
                offenders.append(f"{name}.{impl} → extra '{meta['extra']}' 가 없다")
    assert not offenders, "구현별 의존성은 extra 로 분리한다:\n" + "\n".join(offenders)


def test_versions_are_pinned_only_by_the_parent() -> None:
    """dependencyManagement — 모듈은 «무엇을» 쓰는지만 적는다."""
    offenders: list[str] = []
    for name, root in MODULES.items():
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        for dep in pyproject["project"].get("dependencies", []):
            if VERSION_PIN.search(dep):
                offenders.append(f"{name}: {dep}")
    assert not offenders, (
        "버전은 부모 pyproject 의 constraint-dependencies 에서만 고정한다:\n" + "\n".join(offenders)
    )
