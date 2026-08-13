"""규칙 5 — **프론트는 API door 외의 백엔드 주소를 모른다** (ADR 0004).

예전 구조는 3단이었다 — 화면 → BFF(Next Route Handlers · Drizzle) → Python API.
BFF 를 지웠으므로 검사할 겹도 바뀌었다. 지금 지키는 것은 넷이다.

  (a) 경로가 평탄하다 — `frontend/web/**`. `apps/<app>/src` 3단 중첩이 안 돌아온다
  (b) 백엔드 주소가 코드에 나타나는 곳은 `lib/` 하나다
  (c) BFF 가 되살아나지 않는다 — `app/api/` · `server/` · Drizzle · 직접 DB
  (d) 워크플로우 엔진을 프론트가 직접 부르지 않는다

(b)는 eslint 의 `no-restricted-syntax` 와 «같은 규칙»을 두 곳에서 건다.
eslint 는 편집기에서 즉시 알려주고, 이 테스트는 규칙이 «꺼졌을 때» 알려준다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "frontend" / "web"
#: 백엔드 주소를 아는 것이 «일»인 유일한 자리.
DOOR = WEB / "lib"

ABSOLUTE_URL = re.compile(r"""["'`]https?://""")
DIRECT_FETCH = re.compile(r"\bfetch\s*\(")
ENGINE_CALL = re.compile(r"""["'`]/?(dagster|airflow|prefect)\b""")
BFF_IMPORT = re.compile(r"""from\s+["'][^"']*(drizzle-orm|graphql-request|/server/)""")
DIRECT_DB = re.compile(r"\b(postgres://|drizzle-orm|pgSchema\()")


def sources(*, exclude_door: bool = False):
    for path in WEB.rglob("*.ts*"):
        parts = set(path.parts)
        if "node_modules" in parts or ".next" in parts:
            continue
        if exclude_door and DOOR in path.parents:
            continue
        yield path


def offenders(pattern: re.Pattern[str], *, exclude_door: bool = False) -> list[str]:
    """주석은 세지 않는다 — 규칙을 «설명하는» 줄이 규칙 위반으로 잡히면 안 된다."""
    found = []
    for path in sources(exclude_door=exclude_door):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("//", 1)[0]
            if pattern.search(code):
                found.append(f"{path.relative_to(REPO)}:{i}")
    return found


def test_the_web_app_is_flat() -> None:
    assert (WEB / "app").is_dir(), "frontend/web/app 이 없다 — 평탄화가 풀렸다"
    nested = REPO / "frontend" / "apps"
    assert not nested.exists(), (
        "frontend/apps/<app>/src 3단 중첩이 돌아왔다 — 앱이 하나면 frontend/web 이다 (ADR 0004)"
    )


def test_the_backend_address_lives_only_in_lib() -> None:
    strays = offenders(ABSOLUTE_URL, exclude_door=True)
    assert not strays, (
        "백엔드 주소는 lib/api.ts 한 곳에서만 읽는다 — door 를 옮길 때 여기만 고친다:\n"
        + "\n".join(strays)
    )


def test_only_the_door_module_calls_fetch() -> None:
    """`door()` 를 안 거치면 에러 형식·캐시 정책이 화면마다 갈린다."""
    strays = offenders(DIRECT_FETCH, exclude_door=True)
    assert not strays, (
        "데이터는 lib/api.ts 의 door() 로 부른다 — 화면이 직접 fetch 하지 않는다:\n"
        + "\n".join(strays)
    )


def test_the_bff_does_not_come_back() -> None:
    assert not (WEB / "app" / "api").exists(), (
        "Next Route Handlers(app/api)가 돌아왔다 — door 가 이미 그 일을 한다 (ADR 0004)"
    )
    assert not (WEB / "server").exists(), "server/ 게이트웨이 계층은 제거됐다"

    strays = offenders(BFF_IMPORT) + offenders(DIRECT_DB)
    assert not strays, "화면은 DB 를 모른다 — 데이터는 door 에서 온다:\n" + "\n".join(strays)


def test_frontend_does_not_call_the_engine() -> None:
    strays = offenders(ENGINE_CALL)
    assert not strays, (
        "실행 상태는 door 의 /runs 로 묻는다 — 엔진을 직접 부르지 않는다:\n" + "\n".join(strays)
    )


def test_eslint_guards_the_same_rule() -> None:
    """**규칙이 꺼지는 것도 변경이다.** 꺼지면 여기서 보인다."""
    config = json.loads((WEB / ".eslintrc.json").read_text(encoding="utf-8"))
    rules = config.get("rules", {})
    assert "no-restricted-syntax" in rules, (
        ".eslintrc.json 의 no-restricted-syntax 가 사라졌다 — lib/ 밖의 절대 URL 을 막던 규칙이다"
    )
    assert "no-restricted-imports" in rules, (
        ".eslintrc.json 의 no-restricted-imports 가 사라졌다 — BFF 재도입을 막던 규칙이다"
    )
