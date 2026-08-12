"""ApplicationContext — **구현을 고르는 유일한 곳.**

Spring Boot 의 부팅 순서를 그대로 따른다.

    Environment 해석
      → 자동설정 후보 수집                            (spring.factories 대응)
        → 각 후보의 @conditional_on_property 판정      (@ConditionalOnProperty 대응)
          → 통과한 것만 호출해 빈 생성                  (@Bean 대응)

── 후보 수집이 두 갈래인 이유 (Spring AOT 와 같은 문제) ─────────────────
개발 중에는 `importlib.metadata.entry_points()` 로 «설치된 것»을 찾는다.
그러나 Nuitka 로 컴파일한 네이티브 아티팩트에는 dist-info 메타데이터가 없고,
동적 import 는 컴파일 시점에 추적되지 않아 «후보가 0개»가 된다.

그래서 빌드 시점에 `tools/aot_registry.py` 가 entry point 를 훑어
`_aot_registry.py` 를 «정적 import 목록»으로 생성한다.
런타임에 그 파일이 있으면 그것을 쓰고, 없으면 entry point 로 떨어진다.

Spring Boot 가 GraalVM native-image 를 위해 AOT 처리를 하는 것과 같은 구조다.
«개발은 동적, 배포는 정적» — 두 경로가 같은 목록을 만든다는 것은
tests/architecture/test_08_native_artifact.py 가 확인한다.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ardp.autoconfigure.conditional import condition_of
from ardp.autoconfigure.environment import Environment
from ardp.autoconfigure.observability import configure_observability
from ardp.autoconfigure.product import ProductDefinition, load_product

GROUP = "ardp.autoconfiguration"


class AutoConfigurationError(RuntimeError):
    """조립 실패는 기동 «전»에 터진다. 반쯤 뜬 상태로 굴러가게 두지 않는다."""


def _candidates() -> dict[str, Callable]:
    """{"vector.pgvector": 함수} 형태. AOT 우선, 없으면 entry point."""
    try:
        from ardp.autoconfigure import _aot_registry

        return dict(_aot_registry.CANDIDATES)
    except ImportError:
        from importlib.metadata import entry_points

        return {ep.name: ep.load() for ep in entry_points(group=GROUP)}


@dataclass
class ApplicationContext:
    env: Environment
    beans: dict[str, Any] = field(default_factory=dict)
    #: 병합이 끝난 제품 정의. 파이프라인·API·화면이 «같은 한 벌»을 본다.
    product: ProductDefinition | None = None
    #: 관측이 «실제로» 켜졌는가. 켠 줄 알았는데 안 켜진 상태를 doctor 가 구분한다.
    observability: bool = False

    def get(self, name: str) -> Any:
        if name not in self.beans:
            raise AutoConfigurationError(f"조립되지 않은 컴포넌트: {name}")
        return self.beans[name]

    def __getattr__(self, name: str) -> Any:
        try:
            return self.__dict__["beans"][name]
        except KeyError as exc:
            raise AttributeError(name) from exc


def _product_of(env: Environment) -> ProductDefinition:
    """제품 정의 + 고객 오버레이. 경로는 «주입»되고 코드가 고객명을 알지 않는다."""
    return load_product(
        env.product_dir,
        env.customer_dir,
        str(env.get("app.customer", "_default")),
    )


def _prefix_of(component: str, env: Environment) -> str:
    """ "vector" → "stores.vector" 처럼 설정 접두사를 찾는다."""
    for group in ("components", "stores"):
        if component in env.sub(group):
            return f"{group}.{component}"
    raise AutoConfigurationError(f"설정에 없는 컴포넌트: {component}")


def bootstrap(
    config_dir: Path | str | None = None, profile: str | None = None
) -> ApplicationContext:
    env = Environment(config_dir, profile)

    # 관측을 «조립 전»에 켠다. 마지막에 켜면 부팅 자체가 트레이스에 안 남고,
    # 조립이 느리거나 실패할 때 그 구간이 비어 원인을 찾을 수 없다.
    observability_on = configure_observability(env)

    ctx = ApplicationContext(env=env, product=_product_of(env))
    ctx.observability = observability_on

    selected: dict[str, str] = {}
    for name, factory in _candidates().items():
        component = name.split(".", 1)[0]
        condition = condition_of(factory)
        if condition is None:
            raise AutoConfigurationError(
                f"{name}: @conditional_on_property 가 없다 — 조건 없는 자동조립은 금지다"
            )
        if not condition.matches(env):
            continue
        if component in selected:
            raise AutoConfigurationError(
                f"{component}: 조건을 만족하는 구현이 둘이다 ({selected[component]}, {name})"
            )
        selected[component] = name
        ctx.beans[component] = factory(env.sub(_prefix_of(component, env)))

    missing = [
        name
        for group in ("components", "stores")
        for name in env.sub(group)
        if name not in ctx.beans
    ]
    if missing:
        raise AutoConfigurationError(
            f"조립되지 않은 컴포넌트: {missing} — 해당 extra 가 설치되지 않았거나 "
            "네이티브 빌드에서 AOT 레지스트리가 누락됐다"
        )

    _wire(ctx)
    return ctx


def _wire(ctx: ApplicationContext) -> None:
    """2단계 조립 — **컴포넌트끼리의 참조는 «전부 만든 뒤에» 연결한다.**

    Spring 의 생성자 주입이 순환 참조에서 setter 주입으로 내려가는 것과 같은 이유다.
    패키저는 오브젝트 스토리지를, 러너는 컨텍스트 전체를 필요로 하는데,
    1단계에서 서로를 요구하면 조립 순서가 곧 설계 제약이 된다.

    규약은 하나뿐이다: `bind(context)` 가 있으면 부른다. 컨텍스트는 «누가»
    그 훅을 갖는지 모른다 — 알기 시작하면 조립 규칙이 하드코딩된다 (test_07).
    """
    for bean in ctx.beans.values():
        hook = getattr(bean, "bind", None)
        if callable(hook):
            hook(ctx)
