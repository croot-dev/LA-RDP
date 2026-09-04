"""규칙 7 — **관측은 «표준 위에» 얹고, SDK 는 조립하는 곳에만 둔다.**

OpenTelemetry API 가 이미 벤더 중립 계약이다. 표준 위에 사설 추상화를 얹으면
교체 가능성은 늘지 않고 결합만 는다. 그래서 `TelemetryPort` 를 만들지 않았다.

그 주장이 성립하려면 지켜져야 하는 것.

  (a) SDK 를 고르는 곳은 설정을 읽는 곳뿐이다 (규칙 2와 같은 이유)
  (b) 설정에만 있고 «읽는 코드가 없는» 값을 만들지 않는다
  (c) 로그 레벨은 «컴포넌트가» 읽는다 — 설정을 읽는 곳이 컴포넌트 하나로 유지된다

── `ardp-core` 가 사라지면서 빠진 것 (2026-09-01) ──────────────────
전에는 여기서 두 가지를 더 봤다.

  · core 가 OTel **SDK** 를 import 하지 않는가
  · core 의 `log.py` 가 여섯이 «같은 모양으로» 찍을 형식을 갖는가
  · core 의 `non_ports.yaml` 에 `TelemetryPort` 를 안 만든 근거가 남아 있는가

셋 다 주제가 `backend/ardp-core/` 였고 그 컴포넌트가 지워졌다. 빈 폴더를 훑고
초록이 되는 검사를 남기는 것이 가장 나쁘므로 지웠다.

**대신 잃은 것이 있다** — 「여섯이 같은 형식으로 찍는다」를 이제 아무도 집행하지
않는다. 각 컴포넌트가 자기 로거를 세우므로 형식이 갈릴 수 있고, 갈리면 컨테이너
로그를 모아 놓고 못 읽는다. 그 검사를 되살리려면 「형식」을 «어디에» 둘지부터
정해야 한다 — core 를 되살리는 것 말고 다른 답이 필요하다 (미정).
"""

from __future__ import annotations

import ast
from pathlib import Path

from tests.architecture.test_01_boundary import MODULES, package_dir, python_sources

REPO = Path(__file__).resolve().parents[2]
BACKEND = REPO / "backend"

#: 설정을 읽고 SDK 를 고르는 유일한 자리 (ADR 0004 · ADR 0009).
API_SRC = BACKEND / "ardp-app-api"
WIRING = API_SRC / "src" / "observability.py"


def imported_paths(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module)
    return out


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


def test_the_log_level_comes_from_the_env() -> None:
    """**로그 레벨을 읽는 컴포넌트가 하나도 없으면 `ARDP_LOG_LEVEL` 은 죽은 키다.**

    실제로 그랬다 (drift C-10). 「예시에만 있고 아무도 안 읽는 설정」은
    있는 것보다 나쁘다 — 고쳐도 아무 일이 안 일어나기 때문이다.

    어느 컴포넌트가 읽어야 하는지는 여기서 정하지 않는다. 서비스로 뜨지 않는
    컴포넌트는 로거를 세울 자리 자체가 없다 (`ardp-packager`).
    """
    readers = [
        name
        for name, root in MODULES.items()
        if any(
            "log_level" in p.read_text(encoding="utf-8")
            for p in python_sources(package_dir(root))
            if p.name == "settings.py"
        )
    ]
    assert readers, "로그 레벨을 읽는 컴포넌트가 하나도 없다 — ARDP_LOG_LEVEL 이 죽은 키가 됐다"
