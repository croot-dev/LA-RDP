"""여러 저장소가 함께 쓰는 SQL 보조 함수를 둔다. 쿼리 자체는 각 저장소 모듈의 상수로 둔다."""

from __future__ import annotations


def like_safe(term: str) -> str:
    """검색어의 `%` 와 `_` 를 이스케이프해 `ILIKE` 패턴에서 문자 그대로 비교하게 한다.

    파라미터 바인딩은 SQL 주입만 막고 와일드카드는 막지 않는다. 역슬래시를 먼저 치환한다.
    나중에 치환하면 앞에서 넣은 이스케이프 문자를 다시 이스케이프하기 때문이다.
    """
    return term.replace("\\", r"\\").replace("%", r"\%").replace("_", r"\_")


def deleted_rows(command_tag: str) -> int:
    """asyncpg 커맨드 태그(`"DELETE 1"`)에서 삭제된 행 수를 꺼낸다.

    `"DELETE 0"` 과 문자열로 비교하면 형식이 조금만 달라도 삭제 실패를 성공으로 판단해 404 대신
    204 를 반환한다. 해석할 수 없는 형식은 0 으로 읽어 404 를 반환한다.
    """
    _, _, count = command_tag.rpartition(" ")
    return int(count) if count.isdigit() else 0
