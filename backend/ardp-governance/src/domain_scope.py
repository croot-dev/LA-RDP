"""분류표(schema/010)의 코드 규칙에 따른 하위 도메인 검색 범위."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class _Hierarchy:
    # 접두사와 구분자를 제외한 숫자 코드 길이. 상위 단계부터 순서대로 선언한다.
    levels: tuple[int, ...]
    # 숫자 접두사로 표현할 수 없는 상위 코드 → 첫 숫자 단계의 범위(양 끝 포함).
    root_ranges: Mapping[str, tuple[int, int]] = field(default_factory=dict)


# 분류가 추가되면 이 선언만 확장한다. 미등록 분류의 계층은 추측하지 않는다.
_HIERARCHIES = {
    "IND": _Hierarchy(
        levels=(2, 3, 4, 5),
        root_ranges={
            "A": (1, 3),
            "B": (5, 8),
            "C": (10, 34),
            "D": (35, 35),
            "E": (36, 39),
            "F": (41, 42),
            "G": (45, 47),
            "H": (49, 52),
            "I": (55, 56),
            "J": (58, 63),
            "K": (64, 66),
            "L": (68, 68),
            "M": (70, 73),
            "N": (74, 76),
            "O": (84, 84),
            "P": (85, 85),
            "Q": (86, 87),
            "R": (90, 91),
            "S": (94, 96),
            "T": (97, 98),
            "U": (99, 99),
        },
    ),
    "TEC": _Hierarchy(levels=(1, 4, 6)),
    "BFN": _Hierarchy(levels=(2, 4, 6)),
}


def _numeric_suffix(lengths: tuple[int, ...]) -> str:
    """연속된 길이는 범위로 묶고, 건너뛰는 단계는 허용 길이만 나열한다."""
    if len(lengths) == 1:
        return rf"[0-9]{{{lengths[0]}}}"
    if lengths == tuple(range(lengths[0], lengths[-1] + 1)):
        return rf"[0-9]{{{lengths[0]},{lengths[-1]}}}"
    return "(" + "|".join(rf"[0-9]{{{length}}}" for length in lengths) + ")"


def descendant_pattern(code: str) -> str | None:
    """SQL에 바인딩할 하위 코드 정규식. 알 수 없는 코드와 말단 코드는 정확 일치만 사용."""
    prefix, separator, value = code.partition("-")
    hierarchy = _HIERARCHIES.get(prefix)
    if not separator or hierarchy is None:
        return None

    escaped_prefix = re.escape(prefix)
    if value in hierarchy.root_ranges:
        start, end = hierarchy.root_ranges[value]
        width = hierarchy.levels[0]
        divisions = "|".join(f"{number:0{width}}" for number in range(start, end + 1))
        suffix = _numeric_suffix(tuple(level - width for level in hierarchy.levels))
        return rf"^{escaped_prefix}-({divisions}){suffix}$"

    if not re.fullmatch(r"[0-9]+", value) or len(value) not in hierarchy.levels:
        return None
    lengths = tuple(level - len(value) for level in hierarchy.levels if level > len(value))
    if not lengths:
        return None
    return rf"^{escaped_prefix}-{value}{_numeric_suffix(lengths)}$"
