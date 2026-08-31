"""`ardp-app-api`의 진단 및 데모 명령을 제공한다."""

from __future__ import annotations

import httpx
from ardp.app.api.gateway.router import GatewaySettings, configured_routes
from ardp.app.api.main import API_PREFIX, create_app
from ardp.app.api.observability import ObservabilitySettings
from ardp.core.cli import line, run


def doctor() -> int:
    """각 중계 대상의 연결 상태와 관측 설정을 확인한다."""
    settings = GatewaySettings()
    reachable = 0

    routes = configured_routes(settings)
    for prefix, base_url, _tag in routes:
        label = prefix
        try:
            response = httpx.get(f"{base_url}/health", timeout=3)
            healthy = response.status_code == 200
            line(label, f"{base_url} → {response.status_code}", healthy)
            reachable += int(healthy)
        except httpx.HTTPError as exc:
            line(label, f"{base_url} → {type(exc).__name__}", False)

    observability = ObservabilitySettings()
    line("관측", f"exporter={observability.otel_exporter}", None)

    total = len(routes)
    print(f"  ─ 중계 대상 {reachable}/{total} 에 닿는다 (안 닿는 것은 502 가 된다)")
    # 중계 대상의 장애 여부와 관계없이 app-api 자체는 실행할 수 있다.
    return 0


def demo() -> int:
    """공개된 중계 접두사와 OpenAPI 계약 경로를 출력한다."""
    settings = GatewaySettings()
    for prefix, base_url, _tag in configured_routes(settings):
        print(f"  {API_PREFIX}{prefix}/*  →  {base_url}{prefix}/*")

    app = create_app()
    declared_paths = sorted(app.openapi()["paths"])
    print(f"\n  계약에 실린 경로 ({len(declared_paths)}개) — 중계는 여기 안 실린다:")
    for path in declared_paths:
        print(f"    {path}")
    return 0


def main() -> int:
    """공통 CLI 실행기에 app-api 명령을 등록한다."""
    return run("ardp-app-api", {"doctor": doctor, "demo": demo})


__all__ = ["demo", "doctor", "main"]
