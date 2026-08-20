"""규칙 9 — **관측은 «표준 위에» 얹고, SDK 는 조립하는 곳에만 둔다.**

`registry.yaml` 의 non_ports 는 `TelemetryPort` 를 만들지 않은 근거를 이렇게 적는다.

    OpenTelemetry API가 이미 벤더 중립 계약이다. 표준 위에 사설 추상화를 얹으면
    교체 가능성은 늘지 않고 결합만 는다.

그 주장이 성립하려면 두 가지가 지켜져야 한다.

  (a) core 는 OTel **API** 만 안다 — SDK·exporter 를 알면 인프라를 아는 것이다
  (b) SDK 를 고르는 곳은 설정을 읽는 곳뿐이다 (규칙 2와 같은 이유)

ADR 0004 로 «설정을 읽는 곳»이 `ardp-autoconfigure` 에서 **`ardp-app-api`**
(`ardp-app-api`)로 옮겨 왔다. 규칙은 그대로고 대상만 바뀐 것이다.

셋째로, 설정에만 있고 «읽는 코드가 없는» 값을 다시 만들지 않는다.
`observability.enabled` 가 오랫동안 그런 상태였다 — 켜져 있다고 믿게 만드는 값이었다.
"""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

from tests.architecture.test_01_boundary import python_sources, top_level_imports

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"
CORE = BACKEND / "ardp-core"
#: 설정을 읽고 SDK 를 고르는 유일한 자리 (ADR 0004).
API_SRC = BACKEND / "ardp-app-api"
WIRING = API_SRC / "src" / "ardp" / "app" / "api" / "observability.py"

#: core 에 들어오면 안 되는 관측 «구현». API 는 계약이므로 여기 없다.
SDK_MODULES = {
    "opentelemetry.sdk",
    "opentelemetry.exporter",
    "opentelemetry.instrumentation",
}


def imported_paths(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module)
    return out


def test_core_uses_the_otel_api_but_not_the_sdk() -> None:
    """SDK 는 exporter·샘플러·리소스를 아는 «인프라»다. core 가 알면 안 된다."""
    offenders = [
        f"{p.relative_to(REPO)} → "
        f"{sorted(m for m in imported_paths(p) if m.startswith(tuple(SDK_MODULES)))}"
        for p in python_sources(CORE)
        if any(m.startswith(tuple(SDK_MODULES)) for m in imported_paths(p))
    ]
    assert not offenders, (
        "ardp-core 가 OpenTelemetry SDK 를 import 한다 — API 만 써야 한다.\n"
        "SDK 선택은 설정을 읽는 곳(ardp-app-api)의 일이다:\n" + "\n".join(offenders)
    )


def test_core_is_instrumented_at_all() -> None:
    """계측이 없으면 위 규칙은 «지킬 것이 없어서» 통과한다. 그것은 통과가 아니다."""
    observability = CORE / "src" / "ardp" / "core" / "observability.py"
    assert observability.exists(), "core 에 관측 모듈이 없다"
    assert "opentelemetry" in top_level_imports(observability) | imported_paths(observability)

    pipeline = (CORE / "src" / "ardp" / "core" / "pipeline" / "__init__.py").read_text("utf-8")
    assert "ardp.pipeline.run" in pipeline, "실행 전체를 감싸는 스팬이 없다"
    assert "ardp.step." in pipeline, "단계마다 스팬이 없다"


def test_sdk_is_configured_only_where_configuration_is_read() -> None:
    """규칙 2와 같은 이유 — 인프라 선택이 여러 곳에 흩어지면 환경마다 코드가 갈린다."""
    offenders = [
        str(p.relative_to(REPO))
        for p in python_sources(BACKEND)
        if API_SRC not in p.parents
        and "tests" not in p.parts
        and any(
            m.startswith(("opentelemetry.sdk", "opentelemetry.exporter")) for m in imported_paths(p)
        )
    ]
    assert not offenders, "ardp-app-api 밖에서 OTel SDK 를 조립한다:\n" + "\n".join(offenders)


def test_observability_settings_are_actually_read() -> None:
    """**설정에만 있고 읽는 코드가 없는 값을 다시 만들지 않는다.**

    `observability.enabled` 가 오랫동안 그런 상태였다. 장애가 났을 때 대시보드를
    열고 나서야 아무것도 안 들어왔다는 것을 알게 되는 종류의 함정이다.

    설정의 소스는 이제 루트 `.env` 다 (ADR 0004). `.env.example` 이 그 목차이고,
    거기 적힌 `ARDP_OTEL_*` 는 전부 배선 코드가 «실제로» 읽어야 한다.
    """
    example = (REPO / ".env.example").read_text(encoding="utf-8")
    declared = {
        line.split("=", 1)[0].strip()
        for line in example.splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    otel_keys = sorted(k for k in declared if k.startswith("ARDP_OTEL_"))
    assert otel_keys, ".env.example 에 ARDP_OTEL_* 가 없다 — 관측 설정이 사라졌다"

    assert WIRING.exists(), f"관측 배선이 없다: {WIRING.relative_to(REPO)}"
    wiring = WIRING.read_text(encoding="utf-8")

    #: pydantic-settings 는 `env_prefix="ARDP_"` + 필드명으로 키를 만든다.
    #: 코드에 나타나는 것은 필드명이므로 키를 필드명으로 접어서 맞춘다.
    unread = sorted(key for key in otel_keys if key[len("ARDP_") :].lower() not in wiring)
    assert not unread, (
        f".env.example 에 있지만 읽는 코드가 없는 관측 설정: {unread} — "
        "쓰이지 않는 설정은 «켜져 있다고 믿게 만드는» 값이다"
    )


def test_telemetry_is_still_declared_as_a_non_port() -> None:
    """구현이 생겼다고 근거가 사라지면 안 된다. 근거는 레지스트리에 남아 있어야 한다."""
    registry = yaml.safe_load(
        (CORE / "src" / "ardp" / "core" / "ports" / "registry.yaml").read_text("utf-8")
    )
    non_ports = {entry["id"]: entry["reason"] for entry in registry.get("non_ports", [])}
    assert "TelemetryPort" in non_ports
    assert "OpenTelemetry" in non_ports["TelemetryPort"]
