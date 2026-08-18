"""`python -m ardp.app.api` — door 가 «무엇을 열어 두었는지»와 «뒤에 닿는지».

door 는 프록시다. 그래서 확인할 것도 둘뿐이다 — 어떤 경로를 여는가, 중계 대상에
닿는가. 도메인 로직이 없으므로 `demo` 가 보여줄 «계산»도 없다.
"""

from __future__ import annotations

import httpx
from ardp.app.api.gateway import CONNECTOR_ROUTES, GatewaySettings
from ardp.app.api.main import API_PREFIX, create_app
from ardp.app.api.observability import ObservabilitySettings
from ardp.core.cli import line, run


def doctor() -> int:
    """중계 대상에 «실제로» 닿아 본다. 안 닿으면 door 는 502 만 내는 문이 된다."""
    settings = GatewaySettings()
    ok = True

    try:
        response = httpx.get(f"{settings.connector_url.rstrip('/')}/health", timeout=3)
        healthy = response.status_code == 200
        line("DataConnector", f"{settings.connector_url} → {response.status_code}", healthy)
        ok = ok and healthy
    except httpx.HTTPError as exc:
        line("DataConnector", f"{settings.connector_url} → {type(exc).__name__}", False)
        ok = False

    otel = ObservabilitySettings()
    line("관측", f"exporter={otel.otel_exporter}", None)
    print("  ─ 설 수 있다" if ok else "  ─ 중계 대상이 뜨지 않았다")
    return 0 if ok else 1


def demo() -> int:
    """**프론트가 보는 표면이 이것뿐이다.** 여기 없는 경로는 화면에서 부를 수 없다."""
    app = create_app()
    published = sorted(app.openapi()["paths"])
    for path in published:
        print(f"  {path}")
    print(f"  ─ {len(published)}개 경로 · 중계 {len(CONNECTOR_ROUTES)}건 (prefix {API_PREFIX})")
    return 0


if __name__ == "__main__":
    code = run("ardp-app-api", {"doctor": doctor, "demo": demo})
    print("end", code)  # ← 여기는 걸린다
    raise SystemExit(code)

