"""relational.postgres — RelationalStorePort 의 한 구현.

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.
Spring Boot 의 @Bean 메서드 하나에 해당하며, 조건이 맞을 때만 호출된다.
"""

from __future__ import annotations

from typing import Any

from ardp.autoconfigure import conditional_on_property


@conditional_on_property("stores.relational.binding", having_value="postgres")
def autoconfigure(props: dict[str, Any]) -> Any:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    raise NotImplementedError("ardp-store-relational:postgres")
