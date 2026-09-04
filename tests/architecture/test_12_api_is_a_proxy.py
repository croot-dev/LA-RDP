"""규칙 10 — **`ardp-app-api` 는 문이지 두뇌가 아니다** (ADR 0004).

`ardp-app-api` 를 하나로 모은 값은 「인증 · 관측 · 레이트리밋 · 에러 형식이 한 곳에서
정해진다」이다. 그 값은 `ardp-app-api` 가 **얇을 때만** 유지된다. 두꺼워지면 `ardp-app-api` 는
「모든 것이 지나가는 곳」이 되고, 그때부터 아무것도 `ardp-app-api` 없이 바뀌지 않는다.

ADR 0004 는 이 결정이 틀렸을 때 무엇이 보이는지를 이렇게 적었다.

    외주 컨테이너를 호출하는 코드가 `ardp-app-api` 안에서 분기하기 시작한다
    (`if provider == …`) → `ardp-app-api` 가 프록시를 넘어 로직을 갖기 시작한 것이다.

그 신호를 사람 눈이 아니라 여기서 잡는다.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from tests.architecture.test_01_boundary import python_sources, top_level_imports

REPO = Path(__file__).resolve().parents[2]
API_SRC = REPO / "backend" / "ardp-app-api" / "src"

#: `ardp-app-api` 가 저장소를 «직접» 열면 프록시가 아니다. 접속은 뒤쪽의 일이다.
STORAGE_DRIVERS = {
    "psycopg",
    "psycopg2",
    "asyncpg",
    "sqlalchemy",
    "sqlite3",
    "boto3",
    "botocore",
    "minio",
    "pymilvus",
    "qdrant_client",
    "pgvector",
    "neo4j",
}

#: 파이프라인 구현 모듈. `ardp-app-api` 가 이것을 import 하면
#: 실행이 그 안으로 들어온 것이다.
PIPELINE_MODULES = ("connector", "governance", "packager", "orchestrator")

#: 외주 컨테이너는 HTTP 로 부른다. 클라이언트가 여럿이면 타임아웃·재시도가 갈린다.
OTHER_HTTP_CLIENTS = {"requests", "urllib3", "aiohttp", "http"}

#: 「공급자마다 다르게」가 시작되는 자리.
PROVIDER_BRANCH = re.compile(r"""\b(provider|vendor|backend|engine|driver)\b\s*(==|!=)\s*["']""")


def sources():
    for path in python_sources(API_SRC):
        if "tests" not in path.parts:
            yield path


def imported_paths(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module)
    return out


def test_the_api_does_not_open_storage_itself() -> None:
    offenders = [
        f"{p.relative_to(REPO)} → {sorted(top_level_imports(p) & STORAGE_DRIVERS)}"
        for p in sources()
        if top_level_imports(p) & STORAGE_DRIVERS
    ]
    assert not offenders, (
        "`ardp-app-api` 가 저장소 드라이버를 직접 import 한다 — 접속 정보는 `.env` 가 갖고,\n"
        "저장소는 뒤쪽이 연다. `ardp-app-api` 는 그 앞을 지나가는 문이다:\n" + "\n".join(offenders)
    )


def test_the_api_does_not_absorb_the_pipeline() -> None:
    """실행 로직이 `ardp-app-api` 안으로 들어오면 규칙 3(엔진 없이 돈다)도 같이 무너진다."""
    offenders = [
        f"{p.relative_to(REPO)} → "
        f"{sorted(m for m in imported_paths(p) if m.startswith(PIPELINE_MODULES))}"
        for p in sources()
        if any(m.startswith(PIPELINE_MODULES) for m in imported_paths(p))
    ]
    assert not offenders, (
        "`ardp-app-api` 가 파이프라인 구현 모듈을 import 한다 — "
        "그것은 요청을 넘길 뿐이다:\n" + "\n".join(offenders)
    )


def test_outsourced_calls_go_through_one_http_client() -> None:
    """`httpx` 하나로 모은다 — 타임아웃·재시도·트레이스 전파가 한 곳에서 정해진다."""
    offenders = [
        f"{p.relative_to(REPO)} → {sorted(top_level_imports(p) & OTHER_HTTP_CLIENTS)}"
        for p in sources()
        if top_level_imports(p) & OTHER_HTTP_CLIENTS
    ]
    assert not offenders, (
        "`ardp-app-api` 의 HTTP 클라이언트는 httpx 하나다 "
        "(`.env` 의 ARDP_OUTSOURCED_TIMEOUT_S 가 붙는 곳):\n" + "\n".join(offenders)
    )


def test_the_api_does_not_branch_on_the_provider() -> None:
    """**ADR 0004 가 «이 결정이 틀렸다면 보인다»고 적은 바로 그 신호.**"""
    offenders = [
        f"{p.relative_to(REPO)}:{i}  {line.strip()}"
        for p in sources()
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if PROVIDER_BRANCH.search(line.split("#", 1)[0])
    ]
    assert not offenders, (
        "`ardp-app-api` 가 공급자별로 분기한다 — 프록시가 아니라 로직을 갖기 시작한 것이다.\n"
        "분기가 필요하면 그것은 뒤쪽(외주 컨테이너 또는 새 모듈)의 일이다:\n" + "\n".join(offenders)
    )
