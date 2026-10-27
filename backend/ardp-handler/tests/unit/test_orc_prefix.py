"""오케스트레이터의 표는 전부 `orc_` 프리픽스를 갖는다

`ardp` 스키마는 커넥터와 같이 쓴다. 표 목록에서 이름만 보고 「누구 것인가」에
답하려고 컴포넌트별 프리픽스를 정했다 — 오케스트레이터는 `orc_` 다 (schema/ddl/006).

여기서 둘을 못 박는다.

1. **만든 표는 빠짐없이 rename 된다.** 001~005 는 이미 적용된 파일이라 옛
   이름으로 만들고, 006 이 바꾼다. 표를 만들고 rename 을 빠뜨리면 새 DB 와
   이미 배포된 DB 의 이름이 갈리고, 어느 쪽이 맞는지 알 수 없게 된다.
2. **코드는 새 이름만 말한다.** 옛 이름이 SQL 에 남으면 migrate 직후부터
   UndefinedTable 이고, 주석에 남으면 읽는 사람이 없는 표를 찾는다.
"""

from __future__ import annotations

import re
from pathlib import Path

MODULE = Path(__file__).resolve().parents[2]
SCHEMA = MODULE / "schema" / "ddl"

#: 우리 것이 아니라서 `orc_` 를 강제하지 않는 이름들.
FOREIGN = {
    # 커넥터 소유 — 저쪽이 `con_` 으로 정했다 (`ardp-connector/schema/003_prefix_con.sql`).
    "con_connections",
    "con_scans",
    "con_scan_items",
    "con_migrations",
}
ALLOWED_OLD = {
    # 함수다, 표가 아니다. rename 은 006 헤더에 «미정»으로 적어 뒀다.
    "run_identity",
    # 적용 기록 표의 옛 이름. `__main__.apply_pending` 의 rename 코드만 말한다.
    "orchestrator_migrations",
    # 005 가 건 유니크 인덱스의 옛 이름. 기록 표 이전에 001~005 가 적용된 DB 를
    # 알아보는 증거라 `__main__._baseline` 이 옛 이름으로 찾아야 한다.
    "component_nm_key",
}


def _sql_corpus() -> str:
    files = sorted(SCHEMA.glob("*.sql"))
    assert files, "DDL 이 하나도 없다 — 빈 집합 위에서 통과하는 검사다"
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_every_created_table_ends_up_prefixed() -> None:
    """`CREATE TABLE ardp.x` 로 만든 표는 orc_ 로 만들었거나, 뒤에서 rename 된다."""
    corpus = _sql_corpus()
    created = set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?ardp\.(\w+)", corpus))
    assert created, "만드는 표가 하나도 안 보인다 — 검사가 공회전한다"

    for name in sorted(created):
        if name.startswith("orc_"):
            continue
        assert re.search(rf"ALTER TABLE ardp\.{name}\s+RENAME TO orc_{name}", corpus), (
            f"`ardp.{name}` 를 만들고 orc_ rename 이 없다 — "
            "새 DB 와 배포된 DB 의 이름이 갈린다 (schema/ddl/006 참고)"
        )


def test_the_code_speaks_only_the_new_names() -> None:
    """src 의 파이썬이 말하는 `ardp.*` 는 전부 orc_ 이거나 남의 표다.

    SQL 문자열만이 아니라 주석·docstring 도 잡는다 — 옛 이름을 «말하는» 곳이
    남아 있으면 읽는 사람이 없는 표를 찾는다.
    """
    offenders: list[str] = []
    for path in sorted((MODULE / "src").rglob("*.py")):
        for name in re.findall(r"ardp\.([a-z_]+)", path.read_text(encoding="utf-8")):
            if name.startswith("orc_") or name in FOREIGN or name in ALLOWED_OLD:
                continue
            offenders.append(f"{path.relative_to(MODULE)}: ardp.{name}")
    assert not offenders, "옛 이름이 남았다 — orc_ 프리픽스로 바꾼다:\n" + "\n".join(offenders)
