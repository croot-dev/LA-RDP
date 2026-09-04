"""컴포넌트 목록 — 다른 구조 검사들이 «무엇을 검사할지»를 여기서 얻는다.

── 규칙 1 은 `ardp-core` 와 함께 끝났다 ────────────────────────────
전에 이 파일은 「`ardp-core` 는 인프라를 모른다」를 집행했다. 그 컴포넌트가
지워졌으므로(2026-09-01) 그 검사는 **빈 폴더를 훑고 초록**이 됐다 — 이 리포가
경계하는 「빈 집합 위에서 통과하는 검사」 그 자체다. 그래서 지웠다.

그 규칙이 지키던 것은 없어지지 않았다. **자리가 옮겨졌을 뿐이다** — core 가
없으니 「공용 계층이 인프라를 물면 여섯이 같이 물린다」는 사고가 애초에
성립하지 않고, 각 컴포넌트가 무엇을 물든 그것은 자기 `pyproject.toml` 에
적히고 자기 이미지에만 실린다 (CLAUDE.md 0장 · ADR 0011).

── 이 파일이 지금 하는 일 ──────────────────────────────────────────
`VENDORED` · `python_sources` · `MODULES` · `package_name` 을 다른 검사들이
가져다 쓴다. 목록의 출처가 한 곳이어야 「어떤 검사는 새 컴포넌트를 보고
어떤 검사는 못 본다」가 안 생긴다.
"""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

#: 스캔에서 빼는 디렉터리. **남의 코드를 우리 규칙으로 검사하지 않는다.**
#:
#: `make install-modules` 가 `backend/<모듈>/.venv` 를 만든다. 그 안의
#: site-packages 를 같이 훑으면 click 이 `os.environ` 을 읽는다는 이유로
#: 우리 규칙이 깨진다 — 규칙이 «남의 사정»으로 흔들리면 아무도 믿지 않게 된다.
EXCLUDED_DIRS = {".venv", "site-packages", "__pycache__", "node_modules", ".next"}

#: **벤더링된 컴포넌트** — 리포 안에 있지만 «우리가 쓴 코드»가 아니다.
#:
#: `backend/ardp-extractor/src/pipeline/**` 는 받은 것이고 한 줄도 고치지 않는다
#: (ADR 0015 · `docs/guide/ardp-extractor.md`). 워크스페이스 members 에도,
#: `Makefile` 의 `MODULES` 에도 없고 자기 `uv.lock` 을 갖는다.
#:
#: **그러면 무엇이 그 폴더를 지키나** — 우리가 얹는 어댑터(`pipeline/service/`)는
#: 그 컴포넌트 «자기» `tests/` 가 본다. 거기 의존성(onnxruntime · opencv)이
#: 루트 `.venv` 에 없어서 여기서는 import 조차 못 한다.
#:
#: 여기 이름을 더하는 것은 **결정**이다. 「우리 규칙 밖에 두겠다」는 선언이므로,
#: 우리가 만드는 컴포넌트를 이 목록에 넣기 시작하면 규칙이 장식이 된다.
VENDORED = {"ardp-extractor"}


def python_sources(root: Path):
    """`root` 아래 **우리가 쓴** 파이썬 파일만."""
    for path in root.rglob("*.py"):
        parts = set(path.parts)
        if not (EXCLUDED_DIRS & parts) and not (VENDORED & parts):
            yield path


def top_level_imports(path: Path) -> set[str]:
    """그 파일이 «무엇을» import 하는지 — 최상위 이름만. 다른 검사들이 쓴다."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return names


#: **워크스페이스 «안»의 모듈** — 루트가 버전을 고정하고 락을 한 벌로 유지하는 대상.
#:
#: 목록을 여기서 «다시» 적지 않고 루트 `pyproject.toml` 의 `members` 를 읽는다.
#: uv 가 보는 것과 검사가 보는 것이 같은 선언이어야 어긋날 수가 없다 — 두 벌이면
#: 새 컴포넌트를 워크스페이스에 넣고 검사에 안 넣는 일이 조용히 생긴다.
#:
#: 밖에 있는 것(`ardp-connector-v2` · `ardp-extractor`)은 **자기 락파일과 자기
#: `tests/` 를 갖는다.** 그것이 「독립 빌드」의 뜻이고, 루트 규칙으로 그쪽을
#: 검사하면 「루트가 버전을 고정한다」가 성립하지 않는 것을 위반으로 읽게 된다.
WORKSPACE_MEMBERS = {
    Path(member).name
    for member in tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["tool"][
        "uv"
    ]["workspace"]["members"]
}

#: 모듈의 «단일 진실»은 pyproject.toml 이다. 그것이 없으면 배포 단위가 아니다.
MODULES = {
    p.parent.name: p.parent
    for p in BACKEND.glob("ardp-*/pyproject.toml")
    if p.parent.name in WORKSPACE_MEMBERS and p.parent.name not in VENDORED
}


def package_name(module_dir: Path) -> str:
    """그 컴포넌트가 «선언한» import 이름. **공식이 아니다.**

    전에는 `ardp-app-api` → `ardp.app.api` 처럼 이름을 계산했다. `ardp-core` 가
    사라지면서 공유 네임스페이스(`ardp.`)도 같이 사라졌고, 이제 컴포넌트는
    자기 패키지 이름을 자기가 정한다.

    **계산하면 곧 거짓이 된다.** 그래서 pyproject 의 `packages` 를 읽는다 —
    빌드가 쓰는 값과 검사가 보는 값이 같아야 어긋날 수가 없다.

    ⚠️ **이 값은 컴포넌트를 «식별»하지 않는다.** 규칙 9 로 전원이 `src` 다.
    컴포넌트를 가리키는 키는 배포 이름(`MODULES` 의 키)이다.
    """
    data = tomllib.loads((module_dir / "pyproject.toml").read_text(encoding="utf-8"))
    packages = (
        data.get("tool", {})
        .get("hatch", {})
        .get("build", {})
        .get("targets", {})
        .get("wheel", {})
        .get("packages", [])
    )
    if not packages:
        raise AssertionError(
            f"{module_dir.name}/pyproject.toml 에 "
            "[tool.hatch.build.targets.wheel] packages 가 없다 — "
            "import 이름을 알 방법이 없다"
        )
    return Path(packages[0]).name


def package_dir(module_dir: Path) -> Path:
    """그 컴포넌트의 패키지가 «실제로 놓인 자리».

    `packages = ["src"]` 면 `…/src` — 자리를 계산하지 않고 선언을 그대로 쓴다.
    """
    data = tomllib.loads((module_dir / "pyproject.toml").read_text(encoding="utf-8"))
    packages = data["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"]
    return module_dir / packages[0]


def load(component: str, module: str = ""):
    """그 컴포넌트의 모듈을 **경로로** 불러온다 — 이름으로는 못 부른다.

    규칙 9 로 소스 루트가 전원 `src` 라, 루트 `.venv` 에서 `import src` 는
    컴포넌트 하나로만 해석된다. 형제의 내부를 보려면 이름을 부를 수 없다.

        load("ardp-app-orchestrator", "stages.table")

    컴포넌트는 «배포 이름»으로 지목하고, 그 안의 자리를 점으로 적는다.

    ⚠️ **제품 코드는 쓰지 않는다.** 컴포넌트 «안»은 상대경로, 경계를 넘는 것은
    HTTP 다 (규칙 2). 검사가 여러 컴포넌트를 가로질러 보기 위한 장치다.
    """
    import sys
    from importlib.util import module_from_spec, spec_from_file_location

    root = package_dir(MODULES[component])
    #: 패키지 자체를 먼저 세운다 — 상대 import(`from .state import …`)가
    #: 풀리려면 부모 패키지가 `sys.modules` 에 있어야 한다.
    alias = component.replace("-", "_")
    if alias not in sys.modules:
        spec = spec_from_file_location(
            alias, root / "__init__.py", submodule_search_locations=[str(root)]
        )
        assert spec and spec.loader, f"{component} 의 패키지를 열 수 없다: {root}"
        package = module_from_spec(spec)
        sys.modules[alias] = package
        spec.loader.exec_module(package)
    if not module:
        return sys.modules[alias]

    from importlib import import_module

    return import_module(f"{alias}.{module}")


def test_the_module_inventory_is_not_empty() -> None:
    """**빈 목록 위에서 통과하는 검사는 통과가 아니다.**

    이 목록이 비면 이 폴더의 검사 대부분이 «아무것도 안 보고» 초록이 된다.
    이 리포에서 실제로 두 번 있었던 사고라 여기에 그물을 둔다.
    """
    assert len(MODULES) >= 2, f"컴포넌트를 찾지 못했다 — 목록의 출처를 확인한다: {sorted(MODULES)}"


def test_every_module_declares_its_package_name() -> None:
    """`package_name()` 이 모든 컴포넌트에서 답을 낸다 — 하나라도 못 내면 다른 검사가 눈이 먼다."""
    named = {name: package_name(path) for name, path in MODULES.items()}
    assert all(named.values()), f"import 이름을 못 읽은 컴포넌트가 있다: {named}"


def test_the_source_root_is_src() -> None:
    """규칙 9 — `src/` 밑에 코드가 «바로» 온다. 겹을 하나 더 두지 않는다.

    전원이 같은 이름(`src`)을 쓰므로 루트 `.venv` 에서는 서로를 가린다. 그것이
    안전한 이유는 **아무도 그 이름으로 import 하지 않기** 때문이다 — 컴포넌트
    «안»은 상대경로, 경계를 넘는 것은 HTTP 다. `test_06` 이 그것을 지고,
    이 검사는 그 전제인 「전원이 `src`」를 지킨다.
    """
    offenders = {
        name: package_name(path) for name, path in MODULES.items() if package_name(path) != "src"
    }
    assert not offenders, (
        "`src` 밑에 패키지 폴더가 한 겹 더 있다 (CLAUDE.md 규칙 9):\n"
        + "\n".join(f"  {n}: packages = [.../{p}]" for n, p in sorted(offenders.items()))
        + "\n\n옮길 때 넷이 같이 간다 — pyproject 의 packages · 그 컴포넌트의 import 를"
        ' 상대경로로 · Makefile 의 PKG_<컴포넌트> · files("<이름>")'
    )
