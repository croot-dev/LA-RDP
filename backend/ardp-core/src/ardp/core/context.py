"""조립된 컴포넌트의 «등록부». **여기서는 아무것도 만들지 않는다.**

만드는 일은 조립하는 쪽(컴포지션 루트)의 몫이다. core 가 구현을 만들면
`boto3` 든 `httpx` 든 core 가 알게 되고, 규칙 1이 깨진다.

── 2단계 조립이 계약인 이유 ────────────────────────────────────────
컴포넌트 중 일부는 «다른 컴포넌트가 다 만들어진 뒤에» 연결되어야 한다.
`BundlePackager` 가 발행 대상 저장소를 받는 것이 그 예다. 생성자에서 받게 하면
조립 순서가 곧 의존 그래프가 되고, 순환이 생기는 순간 손으로 순서를 맞추게 된다.

그래서 «만들기»와 «연결하기»를 나눈다. `bind(context)` 를 가진 컴포넌트는
등록부가 완성된 뒤에 한 번 호출받는다.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class ComponentMissing(KeyError):
    """등록되지 않은 컴포넌트를 찾았다. **빈 값으로 넘어가지 않는다.**

    없는 것을 `None` 으로 돌려주면 단계가 «성공한 채로» 아무것도 안 하고 끝난다.
    그 사실은 산출물이 빈 것을 누가 볼 때까지 드러나지 않는다.
    """


class EnvView:
    """설정을 «읽기 전용»으로 본다.

    파이프라인 코드가 설정을 쓰지 않는다는 것을 타입으로 말한다. 값의 출처는
    루트 `.env` 하나이고(ADR 0004), 그것을 여기로 옮기는 것은 조립하는 쪽의 일이다.
    """

    def __init__(self, values: Mapping[str, Any] | None = None) -> None:
        self._values = dict(values or {})

    def get(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)

    def __contains__(self, key: object) -> bool:
        return key in self._values


class Context:
    """`ctx` — 단계가 손에 쥐는 전부.

    단계는 `ctx.get("connector")` 처럼 «이름»으로 컴포넌트를 찾는다. 이름으로
    찾는 이유는 단계가 구현 타입을 몰라야 하기 때문이고, 그것이 포트의 존재 이유다.
    """

    def __init__(
        self,
        beans: Mapping[str, Any] | None = None,
        env: EnvView | Mapping[str, Any] | None = None,
    ) -> None:
        self.beans: dict[str, Any] = dict(beans or {})
        self.env = env if isinstance(env, EnvView) else EnvView(env)

    def get(self, name: str) -> Any:
        try:
            return self.beans[name]
        except KeyError as exc:
            available = ", ".join(sorted(self.beans)) or "(없음)"
            raise ComponentMissing(
                f"컴포넌트 {name!r} 이 등록되지 않았다 — 등록된 것: {available}"
            ) from exc

    def register(self, name: str, component: Any) -> Context:
        self.beans[name] = component
        return self

    def bind(self) -> Context:
        """등록부가 «완성된 뒤» 연결 단계를 한 번 돈다. 호출은 멱등이어야 한다."""
        for component in self.beans.values():
            binder = getattr(component, "bind", None)
            if callable(binder):
                binder(self)
        return self


__all__ = ["ComponentMissing", "Context", "EnvView"]
