"""저장소들이 함께 쓰는 SQL 조각.

여기에 쿼리를 두지 않습니다. 쿼리는 각 저장소가 자기 상수로 갖습니다.
"""

from __future__ import annotations


def like_safe(term: str) -> str:
    """`ILIKE` 패턴 안에서 `%` 와 `_` 를 리터럴로 만듭니다.

    `report_2026` 을 검색하면 `_` 가 아무 글자로 해석되어 `report-2026` 도 걸리고,
    `100%` 를 검색하면 그 뒤가 전부 와일드카드가 됩니다. 파라미터 바인딩은 SQL
    주입을 막지 와일드카드를 막지 않습니다.

    역슬래시를 먼저 치환합니다. 나중에 하면 앞에서 넣은 이스케이프를 다시 이스케이프합니다.
    """
    return term.replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_")


def deleted_rows(command_tag: str) -> int:
    """asyncpg 의 커맨드 태그(`"DELETE 1"`)에서 지워진 행 수를 꺼냅니다.

    태그를 `"DELETE 0"` 문자열과 같은지로 비교하면 형식이 조금만 달라져도
    지워지지 않은 것이 지워진 것으로 뒤집힙니다. 그때 API 는 404 를 내야 할
    자리에서 204 를 냅니다. 숫자를 꺼내 세면 문자열 형식에 기대지 않습니다.

    **알 수 없는 형식은 0 으로 읽습니다.** 여기서 성공으로 읽으면, 지워졌는지
    아닌지 우리가 모르는데 지워졌다고 말하는 것이 됩니다. 0 이면 404 로 나가고
    호출자가 다시 확인하게 됩니다.
    """
    _, _, count = command_tag.rpartition(" ")
    return int(count) if count.isdigit() else 0
