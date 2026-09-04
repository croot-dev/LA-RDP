"""커넥터의 표는 전부 `con_` 프리픽스를 갖는다.

`ardp` 스키마는 오케스트레이터와 같이 쓴다. 표 목록에서 이름만 보고 누구
것인지에 답하려고 컴포넌트별 프리픽스를 정했다. 커넥터는 `con_` 이고
오케스트레이터는 `orc_` 다 (`schema/003_prefix_con.sql`).

여기서 둘을 못 박는다.

1. **만든 표는 빠짐없이 rename 된다.** 001 · 002 는 이미 적용된 파일이라 옛
   이름으로 만들고 003 이 바꾼다. 표를 새로 만들면서 rename 을 빠뜨리면 새 DB 와
   이미 배포된 DB 의 이름이 갈리고, 어느 쪽이 맞는지 알 수 없게 된다.
2. **코드는 새 이름만 말한다.** 옛 이름이 SQL 에 남으면 migrate 직후부터
   UndefinedTable 이고, 주석에 남으면 읽는 사람이 없는 표를 찾는다.

짝이 되는 검사가 오케스트레이터에도 있다
(`backend/ardp-app-orchestrator/tests/unit/test_orc_prefix.py`).
"""

from __future__ import annotations

import re
from pathlib import Path

MODULE = Path(__file__).resolve().parents[2]
SCHEMA = MODULE / "schema"

#: 오케스트레이터 소유의 표는 `orc_` 로 시작한다. 이름을 하나씩 적으면 저쪽이
#: 표를 더할 때마다 여기도 늘려야 하고, 안 늘리면 이 검사가 남의 표를 우리
#: 위반으로 잡는다. 접두사로 넘긴다.
FOREIGN_PREFIX = "orc_"

#: 003 이 바꾸기 전의 이름을 말해도 되는 자리.
ALLOWED_OLD = {
    # 적용 기록 표의 옛 이름. `migrate._BOOTSTRAP` 의 rename 코드만 말한다.
    "schema_migrations",
}


def _sql_corpus() -> str:
    files = sorted(SCHEMA.glob("*.sql"))
    assert files, "DDL 이 하나도 없다 — 빈 집합 위에서 통과하는 검사다"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_every_created_table_ends_up_prefixed() -> None:
    """`CREATE TABLE ardp.x` 로 만든 표는 con_ 로 만들었거나 뒤에서 rename 된다."""
    corpus = _sql_corpus()
    created = set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?ardp\.(\w+)", corpus))
    assert created, "만드는 표가 하나도 안 보인다 — 검사가 공회전한다"

    for name in sorted(created):
        if name.startswith("con_"):
            continue
        assert re.search(rf"ALTER TABLE ardp\.{name}\s+RENAME TO con_{name}", corpus), (
            f"`ardp.{name}` 를 만들고 con_ rename 이 없다 — "
            "새 DB 와 배포된 DB 의 이름이 갈린다 (schema/003_prefix_con.sql 참고)"
        )


def test_the_code_speaks_only_the_new_names() -> None:
    """src 의 파이썬이 말하는 `ardp.*` 는 전부 con_ 이거나 남의 표다.

    SQL 문자열만이 아니라 주석과 docstring 도 잡는다. 옛 이름을 말하는 곳이
    남아 있으면 읽는 사람이 없는 표를 찾는다.
    """
    offenders: list[str] = []
    for path in sorted((MODULE / "src").rglob("*.py")):
        for name in re.findall(r"ardp\.([a-z_]+)", path.read_text(encoding="utf-8")):
            if name.startswith("con_") or name.startswith(FOREIGN_PREFIX) or name in ALLOWED_OLD:
                continue
            offenders.append(f"{path.relative_to(MODULE)}: ardp.{name}")
    assert not offenders, "옛 이름이 남았다 — con_ 프리픽스로 바꾼다:\n" + "\n".join(offenders)


def test_the_rename_covers_indexes_and_constraints() -> None:
    """**RENAME TABLE 은 인덱스와 제약의 이름을 안 바꾼다.**

    안 바꾸면 psql 의 표 정보와 에러 메시지에 옛 이름이 남아, 이 제약이 어느 표
    것인지를 다시 찾게 된다. 001 · 002 가 직접 이름을 지은 인덱스가 003 에
    빠짐없이 들어 있는지 본다. 제약은 자동 생성이라 여기서 못 세고, 표 하나에
    PK 하나씩 있는지로 확인한다.
    """
    corpus = _sql_corpus()

    named_indexes = set(re.findall(r"CREATE (?:UNIQUE )?INDEX (?:IF NOT EXISTS )?(\w+)", corpus))
    assert named_indexes, "이름을 지은 인덱스가 하나도 없다 — 검사가 공회전한다"

    missing = sorted(
        name
        for name in named_indexes
        if not name.startswith("con_")
        and not re.search(rf"ALTER INDEX ardp\.{name}\s+RENAME TO con_{name}", corpus)
    )
    assert missing == [], f"인덱스에 con_ rename 이 없다: {missing}"

    renamed_tables = set(re.findall(r"ALTER TABLE ardp\.(\w+)\s+RENAME TO con_", corpus))
    for table in sorted(renamed_tables):
        assert re.search(rf"RENAME CONSTRAINT {table}_pkey\s+TO con_{table}_pkey", corpus), (
            f"`{table}` 를 rename 하면서 PK 이름(`{table}_pkey`)을 안 바꿨다"
        )
