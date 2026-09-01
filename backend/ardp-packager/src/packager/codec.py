"""코덱 — 계약 객체 ↔ JSON. **직렬화가 한 벌인 이유.**

같은 `StepManifest` 가 세 곳을 지나간다.

    엔진 → 오브젝트 스토리지의 manifest.json
    엔진 → stdout JSONL 리포트 → 러너 어댑터   (ADR-0003)
    오케스트레이터 자산 → IOManager 봉투 → 다음 자산

세 곳이 각자 dict 를 만들면 어느 하나가 조용히 달라지고, 그때 계보가 끊긴다.
이전 IOManager 는 `asdict()` 로 쓰고 `json.loads()` 로 읽어 **dict 를 돌려줬다** —
받는 쪽 타입 선언은 `StepManifest` 였다. 그런 왕복은 여기서 끝낸다.
"""

from __future__ import annotations

import dataclasses
from enum import Enum
from typing import Any, TypeVar, get_args, get_origin, get_type_hints

T = TypeVar("T")


def to_dict(obj: Any) -> Any:
    """dataclass · Enum · 컨테이너를 JSON 이 아는 것으로만 낮춘다."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_dict(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, (list, tuple)):
        return [to_dict(v) for v in obj]
    if isinstance(obj, dict):
        return {str(k): to_dict(v) for k, v in obj.items()}
    return obj


def _unwrap_optional(tp: Any) -> Any:
    """`X | None` 에서 X 를 꺼낸다. 없으면 그대로."""
    args = [a for a in get_args(tp) if a is not type(None)]
    return args[0] if get_origin(tp) is not None and len(args) == 1 else tp


def from_dict(cls: type[T], payload: Any) -> T:
    """`to_dict` 의 역. **타입 힌트를 보고 중첩까지 복원한다.**

    `tuple[ArtifactRef, ...]` 이면 리스트를 튜플로, 원소를 ArtifactRef 로 되돌린다.
    이것이 없으면 봉투를 건넌 순간 dataclass 가 dict 로 바뀌어 있다.
    """
    if payload is None:
        return None  # type: ignore[return-value]
    if not dataclasses.is_dataclass(cls):
        return payload  # type: ignore[return-value]

    hints = get_type_hints(cls)
    kwargs: dict[str, Any] = {}
    for f in dataclasses.fields(cls):
        if f.name not in payload:
            continue
        kwargs[f.name] = _restore(hints.get(f.name, Any), payload[f.name])
    return cls(**kwargs)  # type: ignore[return-value]


def _restore(tp: Any, value: Any) -> Any:
    tp = _unwrap_optional(tp)
    if value is None:
        return None
    if dataclasses.is_dataclass(tp) and isinstance(value, dict):
        return from_dict(tp, value)
    if isinstance(tp, type) and issubclass(tp, Enum):
        return tp(value).value  # 계약은 원시 문자열을 담는다
    origin = get_origin(tp)
    if origin in (tuple, list) and isinstance(value, (list, tuple)):
        args = [a for a in get_args(tp) if a is not Ellipsis]
        inner = args[0] if args else Any
        restored = [_restore(inner, v) for v in value]
        return tuple(restored) if origin is tuple else restored
    return value
