"""llm.local — LLMPort 의 한 구현. **모델 게이트웨이 없이 도는 결정적 대체물.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

LLM 포트를 둔 이유는 「도메인 코드가 모델을 직접 부르지 않게」이지
「항상 모델을 부르게」가 아니다. 게이트웨이가 없는 환경에서 조립이 실패하면
그 규칙은 개발 편의를 위해 우회된다 — 우회되는 규칙은 규칙이 아니다.

이 구현은 스키마 힌트에 선언된 키만 채운 «빈 응답»을 결정적으로 돌려준다.
품질은 없지만 계약(JSON 모양·버전 기록)은 정확히 같다.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ardp.autoconfigure import conditional_on_property


class LocalLLM:
    name = "local"

    def __init__(self, model_version: str) -> None:
        self.model_version = model_version

    def complete_json(self, system: str, user: str, schema_hint: str) -> dict:
        """같은 입력 → 같은 출력. 재현성 검증에서 모델의 변덕을 배제한다."""
        seed = hashlib.blake2b(
            f"{system}\x00{user}\x00{schema_hint}".encode(), digest_size=8
        ).hexdigest()
        try:
            shape = json.loads(schema_hint)
        except (TypeError, ValueError):
            shape = {}
        keys = list(shape.get("properties", {})) if isinstance(shape, dict) else []
        return {"_seed": seed, "_model": self.model_version, **{k: None for k in keys}}


@conditional_on_property("components.llm.binding", having_value="local")
def autoconfigure(props: dict[str, Any]) -> LocalLLM:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return LocalLLM(model_version=str(props.get("model", "local-deterministic-1")))
