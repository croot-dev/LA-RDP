"""규칙 6 — 네이티브 아티팩트에서 깨질 코드를 «컴파일 전에» 잡는다.

Nuitka standalone 은 다음 셋을 그대로 두면 «조용히» 실패한다.
빌드는 성공하고 실행도 되지만, 컴포넌트가 0개이거나 설정 파일을 못 찾는다.

  (a) 리포 디렉토리 구조를 가정하는 경로 계산 (`__file__` 로 부모를 거슬러 올라가기)
  (b) 패키지 데이터를 `open()` / `Path` 로 읽기 — importlib.resources 를 써야 한다
  (c) entry point 조회에만 의존 — dist-info 가 없는 아티팩트에서는 후보가 0개다

(c)는 AOT 레지스트리로 푼다. 여기서는 «두 경로가 같은 목록을 만드는지»까지 본다.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
AUTOCONFIGURE = BACKEND / "ardp-autoconfigure" / "src" / "ardp" / "autoconfigure"
MODULES = {p.parent.name: p.parent for p in BACKEND.glob("ardp-*/component.yaml")}

#: `Path(__file__).resolve().parents[N]` — 리포 구조를 가정하는 전형적 패턴.
REPO_WALK = re.compile(r"__file__.*parents\[\d+\]")
#: 패키지 데이터를 평범한 파일로 읽는 패턴.
RAW_RESOURCE = re.compile(r"""(open|read_text|read_bytes)\(\s*.*resources[/\\]""")


def sources():
    for path in BACKEND.rglob("*.py"):
        if "tests" not in path.parts:
            yield path


def test_no_repo_layout_assumptions() -> None:
    """컴파일된 바이너리 옆에는 backend/ 도 config/ 도 없다."""
    offenders = [
        f"{p.relative_to(REPO)}:{i}"
        for p in sources()
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if REPO_WALK.search(line.split("#", 1)[0])
    ]
    assert not offenders, (
        "리포 구조를 가정한 경로 계산 — 네이티브 아티팩트에서 깨진다.\n"
        "설정 경로는 ARDP_CONFIG_DIR 로 주입하고, 패키지 데이터는 importlib.resources 로 읽는다:\n"
        + "\n".join(offenders)
    )


def test_package_data_is_read_through_importlib_resources() -> None:
    offenders = [
        f"{p.relative_to(REPO)}:{i}"
        for p in sources()
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if RAW_RESOURCE.search(line.split("#", 1)[0])
    ]
    assert not offenders, (
        "패키지 리소스는 importlib.resources 로 읽는다 — 경로로 읽으면 컴파일 후 사라진다:\n"
        + "\n".join(offenders)
    )


def test_context_falls_back_but_prefers_the_aot_registry() -> None:
    """개발은 동적, 배포는 정적. 두 경로가 «둘 다» 있어야 한다."""
    context = (AUTOCONFIGURE / "context.py").read_text(encoding="utf-8")
    assert "_aot_registry" in context, "AOT 경로가 없다 — 네이티브 빌드에서 후보가 0개가 된다"
    assert "entry_points" in context, "동적 경로가 없다 — 개발 중 새 모듈이 잡히지 않는다"


def test_aot_generator_covers_every_declared_implementation() -> None:
    """생성기가 훑는 entry point 그룹과 모듈 기술서의 구현 목록이 같은 세계를 가리키는가."""
    generator = (REPO / "tools" / "aot_registry.py").read_text(encoding="utf-8")
    assert 'GROUP = "ardp.autoconfiguration"' in generator

    declared = {
        f"{yaml.safe_load((root / 'component.yaml').read_text(encoding='utf-8'))['config_prefix'].split('.')[-1]}.{impl}"
        for root in MODULES.values()
        for impl in yaml.safe_load((root / "component.yaml").read_text(encoding="utf-8")).get(
            "implementations", {}
        )
    }
    registered: set[str] = set()
    for root in MODULES.values():
        import tomllib

        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        registered |= set(
            data.get("project", {}).get("entry-points", {}).get("ardp.autoconfiguration", {})
        )
    assert declared == registered, (
        f"기술서와 entry point 가 어긋난다 — AOT 생성물도 함께 어긋난다: "
        f"{sorted(declared ^ registered)}"
    )


def test_nuitka_args_are_declared_as_a_file() -> None:
    """빌드 인자가 코드리뷰 대상이어야 «누가 언제 --include 를 뺐는지» 추적된다."""
    args_file = REPO / "build" / "nuitka" / "engine.args"
    assert args_file.exists(), "build/nuitka/engine.args 가 없다"
    body = args_file.read_text(encoding="utf-8")
    assert "--include-package-data=ardp" in body, "패키지 데이터 포함 지시가 없다 — 리소스가 빠진다"
    assert "--nofollow-import-to=dagster" in body, (
        "엔진 바이너리는 워크플로우 엔진을 몰라야 한다 (규칙 3)"
    )


def test_generated_registry_is_not_committed() -> None:
    """생성물을 커밋하면 언젠가 손으로 고쳐진다. 빌드 때 만든다."""
    assert not (AUTOCONFIGURE / "_aot_registry.py").exists(), (
        "_aot_registry.py 는 생성물이다 — 커밋하지 않고 빌드 단계에서 만든다"
    )
