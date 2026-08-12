"""Environment — **설정을 읽는 유일한 곳.** (Spring 의 Environment / PropertySource)

우선순위 (뒤가 앞을 덮는다):

    1. 각 모듈의 패키지 리소스 application.yaml     모듈이 소유한 기본값
    2. <config_dir>/application.yaml                전 환경 공통
    3. <config_dir>/application-<profile>.yaml      환경 차이는 여기서 끝난다
    4. 환경변수 ARDP_<GROUP>__<KEY>__<PROP>          컨테이너 · K8s Secret

`profile` 은 «기록용»이다. 코드가 이 값을 읽어 분기하면 규칙 위반이다 —
구현 선택은 `binding` 프로퍼티로 «명시적으로» 이루어진다.

── 네이티브 빌드에서 지켜야 할 두 가지 ────────────────────────────────
1. 리소스는 «파일시스템 경로»가 아니라 `importlib.resources` 로 읽는다.
   컴파일된 아티팩트에는 리포 디렉토리가 존재하지 않는다.
2. `config_dir` 은 «런타임에 주입»된다 (`ARDP_CONFIG_DIR`, 기본 `./config`).
   바이너리 옆이나 K8s ConfigMap 마운트 지점을 가리키며, 소스 트리를 가정하지 않는다.
"""

from __future__ import annotations

import os
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

ENV_PREFIX = "ARDP_"
NESTED = "__"
RESOURCE_NAME = "resources/application.yaml"

#: 경로 주입용 변수. 프로퍼티 트리로 들어가면 안 된다 — 위치는 설정의 «내용»이 아니다.
_RESERVED = frozenset({"ARDP_PROFILE", "ARDP_CONFIG_DIR", "ARDP_PRODUCT_DIR", "ARDP_CUSTOMER_DIR"})


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _coerce(raw: str) -> Any:
    """환경변수는 전부 문자열로 온다. yaml 규칙으로 되돌린다."""
    try:
        return yaml.safe_load(raw)
    except yaml.YAMLError:
        return raw


def _resource_packages() -> list[str]:
    """기본값 리소스를 가진 패키지 목록.

    AOT 레지스트리가 있으면 그것을 쓴다(네이티브 빌드). 없으면 entry point 로 찾는다(개발).
    """
    try:
        from ardp.autoconfigure import _aot_registry

        return list(_aot_registry.RESOURCE_PACKAGES)
    except ImportError:
        from importlib.metadata import entry_points

        found: set[str] = set()
        for ep in entry_points(group="ardp.autoconfiguration"):
            found.add(ep.value.split(":")[0].rsplit(".", 1)[0])
        return sorted(found)


class Environment:
    """설정 · 제품 정의의 «위치»를 정하는 곳이기도 하다.

    세 경로 전부 런타임 주입이다. 컴파일된 바이너리 옆에는 리포 디렉토리가 없고,
    K8s 에서는 ConfigMap 마운트 지점이 다르기 때문이다.

        ARDP_CONFIG_DIR    config/      우리 애플리케이션 스키마
        ARDP_PRODUCT_DIR   product/     제품 정의 (데이터)
        ARDP_CUSTOMER_DIR  customer/    고객 오버레이 (데이터)
    """

    def __init__(
        self,
        config_dir: Path | str | None = None,
        profile: str | None = None,
        product_dir: Path | str | None = None,
        customer_dir: Path | str | None = None,
    ) -> None:
        self.config_dir = Path(config_dir or os.environ.get("ARDP_CONFIG_DIR", "config"))
        self.profile = profile or os.environ.get("ARDP_PROFILE", "local")
        self.product_dir = Path(product_dir or os.environ.get("ARDP_PRODUCT_DIR", "product"))
        self.customer_dir = Path(customer_dir or os.environ.get("ARDP_CUSTOMER_DIR", "customer"))
        self._props = self._resolve()

    # ── PropertySource 1 — 모듈이 소유한 기본값 ──────────────────────
    def _module_defaults(self) -> dict[str, Any]:
        acc: dict[str, Any] = {}
        for package in _resource_packages():
            try:
                text = resources.files(package).joinpath(RESOURCE_NAME).read_text(encoding="utf-8")
            except (FileNotFoundError, ModuleNotFoundError, NotADirectoryError):
                continue
            acc = _merge(acc, yaml.safe_load(text) or {})
        return acc

    # ── PropertySource 4 — 환경변수 ─────────────────────────────────
    def _env(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, raw in os.environ.items():
            if not key.startswith(ENV_PREFIX) or key in _RESERVED:
                continue
            path = key[len(ENV_PREFIX) :].lower().split(NESTED)
            cursor = out
            for part in path[:-1]:
                cursor = cursor.setdefault(part, {})
            cursor[path[-1]] = _coerce(raw)
        return out

    def _resolve(self) -> dict[str, Any]:
        props = self._module_defaults()

        common = self.config_dir / "application.yaml"
        if not common.exists():
            raise FileNotFoundError(f"공통 설정이 없다: {common} — ARDP_CONFIG_DIR 를 확인한다")
        props = _merge(props, yaml.safe_load(common.read_text(encoding="utf-8")) or {})

        overlay = self.config_dir / f"application-{self.profile}.yaml"
        if not overlay.exists():
            raise FileNotFoundError(f"프로파일 설정이 없다: {overlay}")
        props = _merge(props, yaml.safe_load(overlay.read_text(encoding="utf-8")) or {})

        return _merge(props, self._env())

    # ── 조회 ─────────────────────────────────────────────────────────
    def get(self, path: str, default: Any = None) -> Any:
        """`get("stores.vector.binding")` 처럼 점 표기로 읽는다."""
        cursor: Any = self._props
        for part in path.split("."):
            if not isinstance(cursor, dict) or part not in cursor:
                return default
            cursor = cursor[part]
        return cursor

    def sub(self, prefix: str) -> dict[str, Any]:
        """@ConfigurationProperties(prefix=...) 에 해당. 서브트리를 통째로 준다."""
        value = self.get(prefix, {})
        return value if isinstance(value, dict) else {}

    @property
    def properties(self) -> dict[str, Any]:
        return self._props
