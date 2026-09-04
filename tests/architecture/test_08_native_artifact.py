"""규칙 6 — 네이티브 아티팩트에서 깨질 코드를 «컴파일 전에» 잡는다.

Nuitka standalone 은 다음 둘을 그대로 두면 «조용히» 실패한다.
빌드는 성공하고 실행도 되지만, 설정 파일을 못 찾거나 리소스가 비어 있다.

  (a) 리포 디렉토리 구조를 가정하는 경로 계산 (`__file__` 로 부모를 거슬러 올라가기)
  (b) 패키지 데이터를 `open()` / `Path` 로 읽기 — importlib.resources 를 써야 한다

── 셋째 항목이 사라진 이유 ─────────────────────────────────────────
예전에는 「entry point 조회에만 의존하면 dist-info 가 없는 아티팩트에서
후보가 0개가 된다」는 문제가 있었고, AOT 레지스트리로 풀었다.
ADR 0004 로 조건부 조립 자체가 사라졌으므로 그 문제도, 그 해법도 없다.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.architecture.test_01_boundary import python_sources

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

#: `Path(__file__).resolve().parents[N]` — 리포 구조를 가정하는 전형적 패턴.
REPO_WALK = re.compile(r"__file__.*parents\[\d+\]")
#: 패키지 데이터를 평범한 파일로 읽는 패턴.
RAW_RESOURCE = re.compile(r"""(open|read_text|read_bytes)\(\s*.*resources[/\\]""")


def sources():
    for path in python_sources(BACKEND):
        if not {"tests", "integration-tests"} & set(path.parts):
            yield path


def test_no_repo_layout_assumptions() -> None:
    """컴파일된 바이너리 옆에는 backend/ 도 .env 도 없다."""
    offenders = [
        f"{p.relative_to(REPO)}:{i}"
        for p in sources()
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if REPO_WALK.search(line.split("#", 1)[0])
    ]
    assert not offenders, (
        "리포 구조를 가정한 경로 계산 — 네이티브 아티팩트에서 깨진다.\n"
        "설정은 `.env` 로 주입하고, 패키지 데이터는 importlib.resources 로 읽는다:\n"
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


def test_nuitka_args_are_declared_as_a_file() -> None:
    """빌드 인자가 코드리뷰 대상이어야 «누가 언제 --include 를 뺐는지» 추적된다."""
    args_file = REPO / "build" / "nuitka" / "engine.args"
    assert args_file.exists(), "build/nuitka/engine.args 가 없다"
    body = args_file.read_text(encoding="utf-8")
    assert "--include-package-data=ardp" in body, "패키지 데이터 포함 지시가 없다 — 리소스가 빠진다"
    assert "--nofollow-import-to=dagster" in body, (
        "엔진 바이너리는 워크플로우 엔진을 몰라야 한다 (규칙 3)"
    )
