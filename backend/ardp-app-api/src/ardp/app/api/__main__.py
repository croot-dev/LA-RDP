"""`python -m ardp.app.api` — `ardp-app-api` 가 «무엇을 중계하는지»와 «뒤에 닿는지».

`ardp-app-api` 는 프록시다. 그래서 확인할 것도 둘뿐이다 — 어떤 접두사를 여는가,
중계 대상에 닿는가. 도메인 로직이 없으므로 `demo` 가 보여줄 «계산»도 없다.
"""

from __future__ import annotations

import httpx
from ardp.app.api.gateway import ROUTES, GatewaySettings
from ardp.app.api.main import API_PREFIX, create_app
from ardp.app.api.observability import ObservabilitySettings
from ardp.core.cli import line, run


def doctor() -> int:
    """중계 대상에 «하나씩» 닿아 본다.

    **항목을 개별로 표시한다** (ADR 0010 §2). 「중계 대상이 안 뜬다」 한 줄로 끝내면
    넷 중 무엇이 문제인지 몰라 `.env` 를 네 번 고치게 된다.

    안 닿는 것이 있어도 `ardp-app-api` 자신은 뜬다 — 뒤가 죽어도 502 만 내고
    자기는 안 죽는 것이 이 컴포넌트의 일이다 (ADR 0011 §4). 그래서 이 검사는
    「설 수 있는가」가 아니라 **「지금 무엇이 안 닿는가」**를 말한다.
    """
    settings = GatewaySettings()
    reachable = 0

    for prefix, field, _tag in ROUTES:
        base = str(getattr(settings, field)).rstrip("/")
        label = f"{prefix} ({field})"
        try:
            response = httpx.get(f"{base}/health", timeout=3)
            healthy = response.status_code == 200
            line(label, f"{base} → {response.status_code}", healthy)
            reachable += int(healthy)
        except httpx.HTTPError as exc:
            line(label, f"{base} → {type(exc).__name__}", False)

    otel = ObservabilitySettings()
    line("관측", f"exporter={otel.otel_exporter}", None)

    total = len(ROUTES)
    print(f"  ─ 중계 대상 {reachable}/{total} 에 닿는다 (안 닿는 것은 502 가 된다)")
    #: 뒤가 안 떠도 «우리는» 설 수 있다. 그래서 0 이다.
    return 0


def demo() -> int:
    """**중계하는 접두사가 이것뿐이다.** 여기 없는 접두사는 404 다.

    개별 경로를 세지 않는다 — bypass 라서 접두사 아래는 무엇이든 지나가고,
    무엇을 여는지는 **컴포넌트가 안다.**
    """
    settings = GatewaySettings()
    for prefix, field, _tag in ROUTES:
        print(f"  {API_PREFIX}{prefix}/*  →  {getattr(settings, field)}{prefix}/*")

    app = create_app()
    declared = sorted(app.openapi()["paths"])
    print(f"\n  계약에 실린 경로 ({len(declared)}개) — 중계는 여기 안 실린다:")
    for path in declared:
        print(f"    {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-app-api", {"doctor": doctor, "demo": demo}))
