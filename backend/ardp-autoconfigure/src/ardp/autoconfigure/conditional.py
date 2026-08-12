"""@ConditionalOnProperty 의 파이썬 네이티브 대응.

Spring:
    @ConditionalOnProperty(name = "ardp.stores.vector.binding", havingValue = "pgvector")

ARDP:
    @conditional_on_property("stores.vector.binding", having_value="pgvector")

데코레이터는 «조건을 함수에 붙여 둘 뿐» 스스로 실행하지 않는다.
판정과 호출은 ApplicationContext 가 부팅 시 한 번에 한다.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

CONDITION_ATTR = "__ardp_condition__"


@dataclass(frozen=True)
class Condition:
    property_path: str
    having_value: Any
    match_if_missing: bool = False

    def matches(self, env) -> bool:
        actual = env.get(self.property_path)
        if actual is None:
            return self.match_if_missing
        return actual == self.having_value


def conditional_on_property(
    property_path: str, *, having_value: Any, match_if_missing: bool = False
) -> Callable:
    def decorate(fn: Callable) -> Callable:
        setattr(fn, CONDITION_ATTR, Condition(property_path, having_value, match_if_missing))
        return fn

    return decorate


def condition_of(fn: Callable) -> Condition | None:
    return getattr(fn, CONDITION_ATTR, None)
