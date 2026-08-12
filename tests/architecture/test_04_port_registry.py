"""레지스트리에 없는 포트는 존재하지 않는다.

문서의 포트 표는 사람용 사본이다. 소유자는 registry.yaml 이며 코드와 어긋나면 실패한다.
각 포트가 «독립 모듈»을 갖는지도 여기서 본다.
"""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
PORTS_DIR = REPO / "backend" / "ardp-core" / "src" / "ardp" / "core" / "ports"
REGISTRY = yaml.safe_load((PORTS_DIR / "registry.yaml").read_text(encoding="utf-8"))

REGISTERED = {p["id"] for p in REGISTRY["ports"]}
EXCLUDED = {p["id"] for p in REGISTRY.get("non_ports", [])}


def declared_ports() -> set[str]:
    found: set[str] = set()
    for path in PORTS_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        found |= {
            n.name for n in ast.walk(tree)
            if isinstance(n, ast.ClassDef) and n.name.endswith("Port")
        }
    return found


def test_declared_ports_match_registry() -> None:
    declared = declared_ports()
    assert not (declared - REGISTERED), f"코드에 있는데 레지스트리에 없다: {sorted(declared - REGISTERED)}"
    assert not (REGISTERED - declared), f"레지스트리에 있는데 코드에 없다: {sorted(REGISTERED - declared)}"
    assert not (declared & EXCLUDED), f"비-포트가 포트로 등장했다: {sorted(declared & EXCLUDED)}"


def test_every_port_has_its_own_module() -> None:
    missing = [
        p["id"]
        for p in REGISTRY["ports"]
        if not (REPO / "backend" / p["artifact"] / "pyproject.toml").exists()
    ]
    assert not missing, f"모듈이 없는 포트: {missing}"
