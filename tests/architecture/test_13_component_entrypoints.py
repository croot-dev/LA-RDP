"""규칙 11 — **모든 컴포넌트를 손으로 불러 볼 수 있어야 한다.**

「import 된다」와 「동작한다」는 다른 문장이다. 계약 테스트는 앞엣것까지만 본다.
개발 중에 「이 구현체가 실제로 도는가」를 확인할 자리가 없으면, 사람들은 파이썬
셸에 붙여 넣는 임시 스크립트를 만든다 — 공유되지 않고, 다음 사람은 다시 만든다.

  (a) 컴포넌트마다 `__main__.py` 가 있다
  (b) 명령 이름이 같다 — `doctor` · `demo`. 여섯 개를 각각 외우지 않는다
  (c) **설치되는 실행 파일**은 서비스로 뜨는 것에만 있다

(c)가 핵심이다. 라이브러리에 `[project.scripts]` 를 달면 언젠가 누군가 운영에서
그것을 돌린다. `python -m` 은 사람이 «의도해야» 도달하므로 그 사고가 나지 않는다.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

from tests.architecture.test_01_boundary import VENDORED

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

#: 벤더링된 것은 뺀다 — 패키지 이름이 `ardp.*` 가 아니라 이 검사의 경로 규칙
#: (`src/ardp/<이름>/__main__.py`)이 애초에 안 맞는다. 그쪽의 짝은
#: `python -m pipeline.service doctor` 이고 그 컴포넌트의 계획서가 그것을 정한다.
MODULES = {
    p.parent.name: p.parent
    for p in BACKEND.glob("ardp-*/pyproject.toml")
    if p.parent.name not in VENDORED
}

#: 실제로 «프로세스로 뜨는» 컴포넌트. 여기 있는 것만 설치되는 명령을 갖는다.
#:
#: `ardp-app-orchestrator` 가 2026-08-25 에 들어왔다 — 콜백을 받는 문(:3071)이
#: 생겼기 때문이다 (ADR 0015 §5). 배선(dagster)은 `dagster dev` 가 띄우므로
#: 그쪽은 여전히 명령을 갖지 않는다. **「프로세스로 뜨는가」가 기준이지
#: 「중요한가」가 아니다** — 라이브러리에 명령을 달면 언젠가 누가 운영에서 그것을 돌린다.
SERVICES = {"ardp-connector", "ardp-app-orchestrator"}

#: 컴포넌트마다 같은 이름으로 있어야 하는 명령.
REQUIRED_COMMANDS = ("doctor",)


def import_name(module_dir: Path) -> str:
    """`ardp-app-api` → `ardp.app.api`."""
    return "ardp." + module_dir.name.removeprefix("ardp-").replace("-", ".")


def main_file(module_dir: Path) -> Path:
    return module_dir / "src" / Path(*import_name(module_dir).split(".")) / "__main__.py"


def test_the_module_list_is_not_empty() -> None:
    assert len(MODULES) >= 2, f"컴포넌트를 찾지 못했다: {sorted(MODULES)}"


def test_every_component_can_be_run_by_hand() -> None:
    """`python -m ardp.<모듈>` 이 닿을 자리가 있는가."""
    missing = [name for name, root in MODULES.items() if not main_file(root).is_file()]
    assert not missing, (
        "손으로 불러 볼 자리가 없는 컴포넌트: " + ", ".join(sorted(missing)) + "\n"
        "`__main__.py` 를 두고 doctor · demo 를 붙인다"
    )


def test_the_commands_are_named_the_same_everywhere() -> None:
    """이름이 컴포넌트마다 다르면 여섯 개를 각각 외워야 한다."""
    offenders: list[str] = []
    for name, root in MODULES.items():
        body = main_file(root).read_text(encoding="utf-8")
        for command in REQUIRED_COMMANDS:
            if f'"{command}"' not in body:
                offenders.append(f"{name}: {command} 가 없다")
    assert not offenders, "명령 이름이 갈렸다:\n" + "\n".join(offenders)


def test_only_services_install_a_command() -> None:
    """**라이브러리에 설치되는 명령을 주면 언젠가 운영에서 돈다.**"""
    offenders: list[str] = []
    for name, root in MODULES.items():
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        scripts = pyproject.get("project", {}).get("scripts", {})
        if scripts and name not in SERVICES:
            offenders.append(f"{name}: {sorted(scripts)}")
    assert not offenders, "서비스가 아닌 컴포넌트가 설치되는 실행 파일을 갖는다:\n" + "\n".join(
        offenders
    )


def test_declared_commands_actually_exist() -> None:
    """**선언된 진입점이 실제로 있는가.**

    `ardp-engine` 이 오래 그렇지 않았다 — Makefile 과 Dockerfile 이 부르는데
    어느 pyproject 에도 선언이 없어서, 부르는 순간 「명령을 찾을 수 없다」로 죽었다.
    """
    offenders: list[str] = []
    for name, root in MODULES.items():
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        for command, target in pyproject.get("project", {}).get("scripts", {}).items():
            module, _, attribute = target.partition(":")
            path = root / "src" / Path(*module.split("."))
            source = path.with_suffix(".py")
            if not source.is_file():
                offenders.append(f"{name}: {command} → {module} 모듈이 없다")
            elif f"def {attribute}(" not in source.read_text(encoding="utf-8"):
                offenders.append(f"{name}: {command} → {target} 함수가 없다")
    assert not offenders, "선언만 있고 없는 진입점:\n" + "\n".join(offenders)
