"""AOT 레지스트리 생성기 — Spring Boot 의 AOT 처리에 해당한다.

왜 필요한가
-----------
`importlib.metadata.entry_points()` 는 설치된 배포판의 dist-info 를 읽는다.
Nuitka 로 컴파일한 standalone 아티팩트에는 그 메타데이터가 없고, 동적 import 는
컴파일 시점에 추적되지 않는다. 그대로 두면 «후보 0개»로 조용히 부팅에 실패한다.

그래서 빌드 «전»에 이 스크립트가 entry point 를 훑어
`_aot_registry.py` 를 정적 import 목록으로 생성한다. Nuitka 는 이 파일의
평범한 import 문을 보고 필요한 모듈을 전부 끌고 들어간다.

    uv run python tools/aot_registry.py --out backend/ardp-autoconfigure/src/ardp/autoconfigure
    uv run python -m nuitka @build/nuitka/engine.args

`--check` 가 «커밋된 생성물과 대조»가 아닌 이유
-----------------------------------------------
생성물은 커밋하지 않는다 — 커밋하면 언젠가 손으로 고쳐진다
(`test_08_native_artifact.py::test_generated_registry_is_not_committed` 가 막는다).
그런데 예전 `--check` 는 커밋된 파일과 비교했으므로 **CI 에서 반드시 실패했다.**
집행할 수 없는 검사는 검사가 아니다.

지금 `--check` 가 확인하는 것은 실제로 중요한 것이다.

    설치된 entry point  ==  모듈 기술서(component.yaml)가 선언한 구현 목록

둘이 어긋나면 네이티브 빌드에서 «있는 줄 알았던 구현이 없다». 컴파일은 성공하고
실행도 되지만 조립에서 터진다 — 배포 후에야 아는 종류의 실패다.
"""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import entry_points
from pathlib import Path

import yaml

GROUP = "ardp.autoconfiguration"
FILENAME = "_aot_registry.py"

HEADER = '''"""자동 생성물 — 손으로 고치지 않는다.

생성: tools/aot_registry.py
검사: make aot-check  /  tests/architecture/test_08_native_artifact.py

이 파일이 있으면 ApplicationContext 는 entry point 를 «훑지 않는다».
네이티브 아티팩트에서 동적 조회가 불가능하기 때문이며, 개발 환경에서는
이 파일이 없어도 entry point 경로로 동일하게 동작한다.
"""

from __future__ import annotations

'''


def collect() -> tuple[dict[str, str], list[str]]:
    """{"vector.pgvector": "ardp.store.vector.pgvector:autoconfigure"} 와 리소스 패키지 목록."""
    candidates = {ep.name: ep.value for ep in entry_points(group=GROUP)}
    packages = sorted({v.split(":")[0].rsplit(".", 1)[0] for v in candidates.values()})
    return dict(sorted(candidates.items())), packages


def declared(repo: Path) -> set[str]:
    """모듈 기술서가 선언한 구현 목록. 이것이 «있어야 할 것»의 진실이다."""
    found: set[str] = set()
    for path in (repo / "backend").glob("ardp-*/component.yaml"):
        spec = yaml.safe_load(path.read_text(encoding="utf-8"))
        prefix = str(spec["config_prefix"]).split(".")[-1]
        found |= {f"{prefix}.{impl}" for impl in spec.get("implementations", {})}
    return found


def render(candidates: dict[str, str], packages: list[str]) -> str:
    lines = [HEADER]
    aliases: dict[str, str] = {}
    for index, (name, target) in enumerate(candidates.items()):
        module, func = target.split(":")
        alias = f"_c{index}"
        aliases[name] = alias
        lines.append(f"from {module} import {func} as {alias}")

    lines.append("\n#: 자동설정 후보. 조건 판정은 런타임에 한다.")
    lines.append("CANDIDATES: dict[str, object] = {")
    for name, alias in aliases.items():
        lines.append(f'    "{name}": {alias},')
    lines.append("}")

    lines.append("\n#: 기본값 리소스(application.yaml)를 가진 패키지.")
    lines.append("RESOURCE_PACKAGES: tuple[str, ...] = (")
    for package in packages:
        lines.append(f'    "{package}",')
    lines.append(")")
    return "\n".join(lines) + "\n"


def main() -> int:
    # 윈도우 콘솔 코드페이지(cp949)에서 한글 오류 메시지가 «출력 도중» 죽는 것을 막는다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="aot_registry")
    parser.add_argument("--out", type=Path, required=True, help="ardp/autoconfigure 디렉토리")
    parser.add_argument(
        "--check",
        action="store_true",
        help="설치된 entry point 가 모듈 기술서와 일치하는지 검사만 한다 (파일을 쓰지 않는다)",
    )
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()

    candidates, packages = collect()
    if not candidates:
        print(
            f"entry point 그룹 '{GROUP}' 이 비어 있다 — 모듈이 설치되지 않았다",
            file=sys.stderr,
        )
        return 1

    if args.check:
        expected = declared(args.repo)
        missing, extra = expected - set(candidates), set(candidates) - expected
        if missing or extra:
            print(
                "entry point 와 모듈 기술서가 어긋난다 — "
                "네이티브 빌드에서 «있는 줄 알았던 구현이 없다».\n"
                f"  기술서에만 있음: {sorted(missing)}\n"
                f"  설치본에만 있음: {sorted(extra)}",
                file=sys.stderr,
            )
            return 1
        print(f"ok: {len(candidates)} candidates, {len(packages)} resource packages")
        return 0

    target = args.out / FILENAME
    target.write_text(render(candidates, packages), encoding="utf-8")
    print(f"{target}: {len(candidates)} candidates, {len(packages)} resource packages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
