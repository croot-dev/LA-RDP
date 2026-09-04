"""삭제 성공 여부를 몇 행이 지워졌는지로 판정한다.

asyncpg 의 `execute` 는 `"DELETE 1"` 같은 커맨드 태그를 돌려준다. 이것을 문자열
`"DELETE 0"` 과 같은지로 비교하면, 태그 형식이 조금만 달라져도 지워지지 않은 것이
지워진 것으로 뒤집힌다. 그때 API 는 404 를 내야 할 자리에서 204 를 낸다.

숫자를 꺼내 세면 모양에 안 기댄다.
"""

from __future__ import annotations

import pytest

from connector.repositories.sql import deleted_rows


@pytest.mark.parametrize(
    ("tag", "expected"),
    [
        ("DELETE 0", 0),
        ("DELETE 1", 1),
        ("DELETE 237", 237),
    ],
)
def test_it_reads_the_row_count_out_of_the_command_tag(tag: str, expected: int) -> None:
    assert deleted_rows(tag) == expected


def test_a_tag_it_does_not_understand_is_not_silently_a_success() -> None:
    """**알 수 없는 형식을 성공으로 읽지 않는다.**

    여기서 0 을 반환하면 지울 것이 없었다는 뜻이 되어 404 로 나간다. 조용히 204 를
    내는 것보다 낫다. 지워졌는지 모르는데 지워졌다고 말하면 안 되기 때문이다.
    """
    assert deleted_rows("DELETE") == 0
    assert deleted_rows("") == 0
    assert deleted_rows("DELETE abc") == 0
