"""규칙 5 — 프론트는 `ardp-app-api` 외의 백엔드 주소를 모른다 (ADR 0004).

제품 경계만 검사한다.

* ARDP API 주소 설정은 ``lib/api/client.ts`` 한 곳에서만 읽는다.
* 프론트는 워크플로우 엔진을 직접 호출하지 않는다.

폴더 배치, ``fetch`` 사용 여부, Next Route Handler나 특정 ESLint 설정은 구현
선택이므로 아키텍처 규칙으로 고정하지 않는다.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "frontend" / "apps" / "portal"
API_CLIENT = WEB / "lib" / "api" / "client.ts"

API_ADDRESS_SETTING = re.compile(r"\b(?:NEXT_PUBLIC_)?ARDP_API_BASE_URL\b")
ENGINE_CALL = re.compile(r"""["'`]/?(dagster|airflow|prefect)\b""")


def sources():
    for path in WEB.rglob("*.ts*"):
        parts = set(path.parts)
        if "node_modules" not in parts and ".next" not in parts:
            yield path


def offenders(pattern: re.Pattern[str], *, exclude: Path | None = None) -> list[str]:
    """주석에 있는 규칙 설명은 위반으로 세지 않는다."""
    found = []
    for path in sources():
        if path == exclude:
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("//", 1)[0]
            if pattern.search(code):
                found.append(f"{path.relative_to(REPO)}:{i}")
    return found


def test_the_backend_address_setting_lives_only_in_the_api_module() -> None:
    assert API_CLIENT.is_file(), (
        "ARDP API 진입점 frontend/apps/portal/lib/api/client.ts 가 없다"
    )

    strays = offenders(API_ADDRESS_SETTING, exclude=API_CLIENT)
    assert not strays, (
        "ARDP API 주소 설정은 lib/api/client.ts 한 곳에서만 읽는다:\n"
        + "\n".join(strays)
    )


def test_frontend_does_not_call_the_engine() -> None:
    strays = offenders(ENGINE_CALL)
    assert not strays, (
        "실행 상태는 apiClient 를 통해 묻는다 — 워크플로우 엔진을 직접 호출하지 않는다:\n"
        + "\n".join(strays)
    )
