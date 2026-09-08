"""`size_text` 는 바이트 수를 사람이 읽는 문구로 바꾼다

숫자는 정렬·계산에 쓰고 문구는 화면 표시에 쓴다. 경계값(1024·10 미만)에서
단위와 소수점 표기가 갈리므로 표로 못박는다.
"""

from __future__ import annotations

import pytest
from ardp_app_orchestrator.api import size_text


@pytest.mark.parametrize(
    ("size_bytes", "expected"),
    [
        (None, None),
        (0, "0 B"),
        (500, "500 B"),
        (1023, "1023 B"),
        (1024, "1.0 KB"),
        (5000, "4.9 KB"),
        (11310, "11 KB"),
        (664950, "649 KB"),
        (12179465, "12 MB"),
        (20803969, "20 MB"),
        (5_000_000_000, "4.7 GB"),
    ],
)
def test_size_text_matches_the_table(size_bytes: int | None, expected: str | None) -> None:
    assert size_text(size_bytes) == expected
