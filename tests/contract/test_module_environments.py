"""계약 — **각 모듈이 «자기가 선언한 것만으로» 서는가.**

공유 venv 에서는 형제 모듈이 깔아 둔 패키지 덕에 «선언하지 않은 의존성»이
조용히 동작한다. `ardp-connector` 가 `httpx` 를 import 하면서 pyproject 에
적지 않아도, `ardp-app-api` 가 깔아 둔 것을 그대로 쓴다. 로컬에서는 전부 초록이고,
그 사실은 그 모듈만 담은 컨테이너를 만들고 나서야 드러난다.

그래서 모듈마다 «자기 의존성만 든» 환경을 두고, 거기서 **모든 하위 모듈을
import 해 본다.** import 는 선언을 검사하는 가장 싼 방법이다.

    make install-modules     환경을 만든다 (락파일은 루트 uv.lock 하나 그대로)

환경이 없으면 **건너뛴다** — 검사 환경(루트 .venv)만으로 개발하는 사람이
이 파일을 지우게 하지 않는다.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from tests.architecture.test_01_boundary import VENDORED

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

#: 하위 모듈을 «전부» 불러 본다. 최상위만 import 하면 어댑터가 쓰는 의존성
#: (boto3 · dagster …)이 검사되지 않는다 — 정작 빠지기 쉬운 것은 그쪽이다.
PROBE = """
import importlib
import pkgutil
import sys

package = importlib.import_module(%r)
failed = []
for info in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
    try:
        importlib.import_module(info.name)
    except Exception as exc:
        failed.append(f"{info.name}: {type(exc).__name__}: {exc}")

if failed:
    print("\\n".join(failed), file=sys.stderr)
    raise SystemExit(1)
print(f"ok {package.__name__}")
"""


def module_dirs() -> list[Path]:
    #: 벤더링된 것은 뺀다 — 워크스페이스 밖이고 패키지 이름이 `ardp.*` 가 아니라
    #: 아래 `import_name()` 의 규칙이 애초에 안 맞는다 (test_01 의 VENDORED).
    return sorted(
        p
        for p in BACKEND.glob("ardp-*")
        if (p / "pyproject.toml").is_file() and p.name not in VENDORED
    )


def import_name(module_dir: Path) -> str:
    """`ardp-app-api` → `ardp.app.api`. 배포 이름과 import 이름의 유일한 규칙이다."""
    return "ardp." + module_dir.name.removeprefix("ardp-").replace("-", ".")


def interpreter(module_dir: Path) -> Path | None:
    for relative in ("Scripts/python.exe", "bin/python"):
        candidate = module_dir / ".venv" / relative
        if candidate.exists():
            return candidate
    return None


@pytest.mark.parametrize("module_dir", module_dirs(), ids=lambda p: p.name)
def test_module_stands_on_its_own_declared_dependencies(module_dir: Path) -> None:
    python = interpreter(module_dir)
    if python is None:
        pytest.skip(f"{module_dir.name} 의 런타임 환경이 없다 — make install-modules")

    proc = subprocess.run(
        [str(python), "-c", PROBE % import_name(module_dir)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, (
        f"{module_dir.name} 이 «자기 환경»에서 서지 못한다 — 선언하지 않은 의존성이 있다.\n"
        f"pyproject.toml 의 dependencies 에 적거나, 그 import 를 없앤다:\n"
        f"{proc.stderr.strip()}"
    )


def test_the_workspace_keeps_a_single_lockfile() -> None:
    """**락은 한 벌이어야 한다.**

    모듈마다 프로젝트를 쪼개면 환경은 갈리지만 락도 6벌이 되고, 같은 라이브러리가
    모듈마다 다른 버전으로 고정된다. 그 어긋남은 두 모듈이 같은 객체를 주고받을 때
    («직렬화는 됐는데 필드가 없다») 드러난다. 버전 고정은 루트 한 곳이다.
    """
    #: 벤더링된 컴포넌트는 «워크스페이스 밖»이라 루트 락이 그 버전을 고정할 수
    #: 없다. 자기 락파일이 그 자리를 대신하는 것이 의도이고, 그것이 없으면
    #: onnxruntime · opencv 같은 무거운 네이티브 의존성이 루트 환경으로 샌다.
    #: **의도적이라는 사실을 여기 적어 둔다** — 안 적으면 다음 사람이 사고로 읽는다.
    strays = [
        str(p.relative_to(REPO))
        for p in BACKEND.glob("ardp-*/uv.lock")
        if p.parent.name not in VENDORED
    ]
    assert not strays, "모듈에 락파일이 생겼다 — 버전 고정은 루트 uv.lock 하나다:\n" + "\n".join(
        strays
    )
    assert (REPO / "uv.lock").is_file(), "루트 uv.lock 이 없다"
