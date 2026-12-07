"""`ardp-app-api` 의 `doctor` · `demo` 명령."""

from __future__ import annotations

import httpx

from .console import line, run
from .gateway.config import GatewaySettings, configured_components
from .main import API_PREFIX, create_app
from .observability import ObservabilitySettings


def doctor() -> int:
    """중계 대상별 `/health` 응답과 관측 설정 점검.

    항상 0 반환. 중계 대상이 내려가 있어도 app-api 자체는 기동 가능하고, 그 요청만
    502 가 되기 때문.
    """
    settings = GatewaySettings()
    reachable = 0

    components = configured_components(settings)
    for component in components:
        try:
            response = httpx.get(f"{component.base_url}/health", timeout=3)
            healthy = response.status_code == 200
            line(
                component.gateway_prefix,
                f"{component.base_url} → {response.status_code}",
                healthy,
            )
            reachable += int(healthy)
        except httpx.HTTPError as exc:
            line(
                component.gateway_prefix,
                f"{component.base_url} → {type(exc).__name__}",
                False,
            )

    observability = ObservabilitySettings()
    line("관측", f"exporter={observability.otel_exporter}", None)

    total = len(components)
    print(f"  ─ 중계 대상 {reachable}/{total} 에 닿는다 (안 닿는 것은 502 가 된다)")
    return 0


def demo() -> int:
    """중계 접두사 → 컴포넌트 주소 대응과 app-api OpenAPI 에 실린 경로 출력."""
    settings = GatewaySettings()
    for component in configured_components(settings):
        print(f"  {API_PREFIX}{component.gateway_prefix}/*  →  {component.base_url}/*")

    app = create_app()
    declared_paths = sorted(app.openapi()["paths"])
    print(f"\n  계약에 실린 경로 ({len(declared_paths)}개) — 중계는 여기 안 실린다:")
    for path in declared_paths:
        print(f"    {path}")
    return 0


def main() -> int:
    """`doctor` · `demo` 명령 실행기."""
    return run("ardp-app-api", {"doctor": doctor, "demo": demo})


__all__ = ["demo", "doctor", "main"]
