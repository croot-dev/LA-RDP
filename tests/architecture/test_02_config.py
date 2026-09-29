"""규칙 2 — **설정의 소스는 루트 `.env` 하나다** (ADR 0004).

예전에는 넷이었다 — 모듈 리소스 → `config/application.yaml` →
`application-<profile>.yaml` → 환경변수. 겹치면 «어느 쪽이 이겼는지»를
실행해 봐야 알았고, 그것이 지우려던 비용의 전부였다.

지금 검사하는 것은 셋이다.

  (a) 설정 계층이 «되살아나지» 않는다 — 모듈 로컬 application.yaml · config/ 금지
  (b) 환경 분기가 코드에 없다 — `ARDP_PROFILE` · profile == "prod" 는 사라졌다
  (c) 값은 `pydantic-settings` 로 읽는다 — 날 `os.environ` 조회 금지

(c)의 예외는 `deploy` · `tests` · `tools` 뿐이다. 그쪽은 «설정을 쓰는» 코드가
아니라 «설정을 주입하거나 흉내내는» 코드다.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from tests.architecture.test_01_boundary import EXCLUDED_DIRS, python_sources

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
EXEMPT = (REPO / "deploy", REPO / "tests", REPO / "tools")

PATTERNS = {
    "환경변수 직접 조회": re.compile(r"\bos\.(getenv|environ)\b"),
    "프로파일 분기": re.compile(r"""\bprofile\b\s*==\s*["'](local|dev|stage|prod)["']"""),
    "고객명 분기": re.compile(r"""\bcustomer\b\s*==\s*["']"""),
    "설정파일 직접 로딩": re.compile(r"""["'][^"']*application-?\w*\.yaml"""),
    "사라진 프로파일 변수": re.compile(r"\bARDP_PROFILE\b"),
}


def sources():
    for path in python_sources(BACKEND):
        exempt = any(x in path.parents for x in EXEMPT)
        if not exempt and not {"tests", "integration-tests"} & set(path.parts):
            yield path


def test_configuration_is_read_only_through_the_env_file() -> None:
    offenders: list[str] = []
    for path in sources():
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0]
            for label, pattern in PATTERNS.items():
                if pattern.search(code):
                    offenders.append(f"{path.relative_to(REPO)}:{i}  [{label}]")
    assert not offenders, (
        "설정은 루트 `.env` 에서 pydantic-settings 로만 읽는다 (ADR 0004):\n" + "\n".join(offenders)
    )


def test_the_configuration_layers_do_not_come_back() -> None:
    """**파일이 없어야 규칙이 지켜진다.** 주석으로는 지켜지지 않는다.

    모듈 안에 기본값 파일이 하나 생기는 순간 설정 소스가 둘이 되고, 그때부터
    「이 값이 어디서 왔나」가 다시 실행해 봐야 아는 질문이 된다.
    """
    strays = sorted(
        str(p.relative_to(REPO))
        for p in [*BACKEND.rglob("application*.yaml"), *BACKEND.rglob("component.yaml")]
        if not (EXCLUDED_DIRS & set(p.parts))
    )
    assert not strays, "모듈 로컬 설정 계층이 되살아났다 — 값은 `.env` 에 둔다:\n" + "\n".join(
        strays
    )
    assert not (REPO / "config").exists(), "config/ 계층은 ADR 0004 로 사라졌다 — `.env` 를 쓴다"


#: `from ardp.autoconfigure import …` · `import ardp.autoconfigure`
AUTOCONFIGURE_IMPORT = re.compile(r"^\s*(from|import)\s+ardp\.autoconfigure\b", re.MULTILINE)
#: 파이썬이 사는 곳 전부. 리포 전체를 훑지 않는다 — `frontend/node_modules` 의
#: pnpm 저장소는 경로가 길어 순회 자체가 깨진다.
PYTHON_ROOTS = ("backend", "tools", "tests", "build")


def python_files():
    for root in PYTHON_ROOTS:
        base = REPO / root
        if base.is_dir():
            yield from python_sources(base)


def test_nothing_calls_the_old_autoconfigure() -> None:
    """**조건부 조립을 부르는 곳은 «한 군데도» 없어야 한다** (ADR 0004).

    모듈은 지웠는데 부르는 쪽이 남으면 그 파일은 import 조차 되지 않는다.
    그런 파일은 「아직 안 고친 것」이 아니라 「죽은 것」이고, 죽은 채로 몇 달을
    버틴다 — 아무도 그 경로를 실행하지 않기 때문이다.
    """
    callers = [
        str(p.relative_to(REPO))
        for p in python_files()
        if AUTOCONFIGURE_IMPORT.search(p.read_text(encoding="utf-8"))
    ]
    assert not callers, (
        "`ardp.autoconfigure` 를 부르는 곳이 남아 있다 — 모듈은 ADR 0004 로 사라졌다:\n"
        + "\n".join(callers)
    )


ENV_PREFIX = re.compile(r"""env_prefix\s*=\s*["']([A-Z0-9_]*)["']""")


def example_keys(path: Path) -> set[str]:
    """`.env.example` 에 주석 처리 없이 적힌 키."""
    if not path.is_file():
        return set()
    return {
        line.split("=", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }


def settings_keys(path: Path) -> set[str]:
    """`BaseSettings` 하위 클래스의 필드가 읽는 환경변수 키.

    키는 `validation_alias` 문자열이 있으면 그 값, 없으면 파일의 `env_prefix`(미지정 시
    `ARDP_`) + 필드명. 같은 파일의 dataclass 필드는 설정이 아니므로 제외.
    """
    body = path.read_text(encoding="utf-8")
    match = ENV_PREFIX.search(body)
    prefix = match.group(1) if match else "ARDP_"
    keys: set[str] = set()
    for node in ast.walk(ast.parse(body)):
        if not isinstance(node, ast.ClassDef):
            continue
        if not any(isinstance(b, ast.Name) and b.id == "BaseSettings" for b in node.bases):
            continue
        for stmt in node.body:
            if not (isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)):
                continue
            if stmt.target.id == "model_config":
                continue
            alias = None
            if isinstance(stmt.value, ast.Call):
                for kw in stmt.value.keywords:
                    if kw.arg == "validation_alias" and isinstance(kw.value, ast.Constant):
                        alias = kw.value.value
            keys.add(alias or f"{prefix}{stmt.target.id.upper()}")
    return keys


def test_every_key_the_code_reads_is_documented_in_the_example() -> None:
    """**`.env.example` 이 설정의 목차다.**

    키가 늘었는데 예시가 안 늘면, 새로 받은 사람의 `.env` 에는 그 키가 없다.
    기본값이 있으면 조용히 틀린 값으로 돌고, 없으면 부팅이 깨진다. 둘 다
    「내 환경만 안 된다」로 나타나서 원인을 찾는 데 하루가 든다.

    목차는 루트 `.env.example` 과, 컴포넌트가 따로 두면 `backend/<이름>/.env.example`.
    워크스페이스 밖 커넥터가 고유 키(`CONNECTOR_*`)를 자기 예시 파일에 두기 때문.
    """
    root = example_keys(REPO / ".env.example")
    undocumented: set[str] = set()
    for path in sources():
        if "BaseSettings" not in path.read_text(encoding="utf-8"):
            continue
        component = BACKEND / path.relative_to(BACKEND).parts[0]
        documented = root | example_keys(component / ".env.example")
        undocumented |= {f"{key} ({component.name})" for key in settings_keys(path) - documented}

    assert not undocumented, (
        f"코드가 읽는데 `.env.example` 에 없는 키: {sorted(undocumented)} — "
        "예시 파일이 설정의 목차다 (ADR 0004)"
    )
