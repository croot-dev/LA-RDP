"""규칙 5 — 자동조립 규약이 지켜지는가.

Spring Boot 의 AutoConfiguration.imports 검증에 해당한다.

  (a) entry point 에 등록된 이름과 모듈의 구현 파일이 일치한다
  (b) 모든 자동조립 함수는 @conditional_on_property 를 갖는다
  (c) ApplicationContext 에 컴포넌트별 if 문이 «없다»
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
MODULES = {p.parent.name: p.parent for p in BACKEND.glob("ardp-*/component.yaml")}
GROUP = 'project.entry-points."ardp.autoconfiguration"'


def entry_points_of(root: Path) -> dict[str, str]:
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    return data.get("project", {}).get("entry-points", {}).get("ardp.autoconfiguration", {})


def test_entry_points_match_implementations() -> None:
    offenders: list[str] = []
    for name, root in MODULES.items():
        spec = yaml.safe_load((root / "component.yaml").read_text(encoding="utf-8"))
        declared = set(spec.get("implementations", {}))
        registered = {k.split(".", 1)[1] for k in entry_points_of(root)}
        if declared != registered:
            offenders.append(f"{name}: 기술서 {sorted(declared)} ≠ entry point {sorted(registered)}")
    assert not offenders, "구현 목록과 entry point 가 어긋난다:\n" + "\n".join(offenders)


def test_every_autoconfigure_declares_a_condition() -> None:
    offenders: list[str] = []
    for name, root in MODULES.items():
        for path in root.rglob("src/**/*.py"):
            text = path.read_text(encoding="utf-8")
            if "def autoconfigure(" in text and "@conditional_on_property" not in text:
                offenders.append(str(path.relative_to(REPO)))
    assert not offenders, (
        "조건 없는 자동조립은 금지다 — @conditional_on_property 를 붙인다:\n" + "\n".join(offenders)
    )


def test_context_has_no_per_component_branching() -> None:
    """컨텍스트에 컴포넌트 이름이 등장하면 조립 규칙이 하드코딩된 것이다."""
    context = (
        BACKEND / "ardp-autoconfigure" / "src" / "ardp" / "autoconfigure" / "context.py"
    ).read_text(encoding="utf-8")
    code = "\n".join(
        line.split("#", 1)[0] for line in context.splitlines() if not line.strip().startswith("#")
    )
    names = [n.replace("ardp-", "").replace("-", "_") for n in MODULES]
    offenders = [n for n in names if re.search(rf'["\']{n}["\']', code)]
    assert not offenders, (
        f"ApplicationContext 가 특정 컴포넌트를 안다: {offenders} — 규약으로 풀어야 한다"
    )
