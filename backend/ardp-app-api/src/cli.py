"""`ardp-app-api`의 진단 및 데모 명령을 제공한다."""

from __future__ import annotations

import httpx
from ardp.core.cli import line, run

from .gateway.config import GatewaySettings, configured_components
from .main import API_PREFIX, create_app
from .observability import ObservabilitySettings


def doctor() -> int:
    """각 중계 대상의 연결 상태와 관측 설정을 확인한다."""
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
    # 중계 대상의 장애 여부와 관계없이 app-api 자체는 실행할 수 있다.
    return 0


def demo() -> int:
    """공개된 중계 접두사와 OpenAPI 계약 경로를 출력한다."""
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
    """공통 CLI 실행기에 app-api 명령을 등록한다."""
    return run("ardp-app-api", {"doctor": doctor, "demo": demo})


__all__ = ["demo", "doctor", "main"]
