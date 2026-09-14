"""마이그레이션은 멱등이다. 두 번 실행해도 안전해야 파드가 둘이어도 된다."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

import asyncpg

from src.config import Settings
from src.db import create_pool
from src.migrate import apply_all, pending


async def test_apply_all_creates_every_table(pool: asyncpg.Pool) -> None:
    rows = await pool.fetch(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'ardp'"
    )
    tables = {row["table_name"] for row in rows}

    assert tables == {
        "con_migrations",
        "con_connections",
        "con_scans",
        "con_scan_items",
        "con_collect_runs",
        # 우리 마이그레이션이 아니라 `pool` 픽스처가 만든다. 오케스트레이터의 표다.
        "orc_job_connection",
    }


async def test_apply_all_is_idempotent(pool: asyncpg.Pool) -> None:
    """두 번째 호출은 아무것도 하지 않는다. 이미 적용한 번호를 DB 가 기억한다."""
    second = await apply_all(pool)

    assert second == []


async def test_pending_orders_by_number_not_alphabetically() -> None:
    """010 이 002 보다 뒤에 와야 한다. 문자열 정렬이면 010 이 앞에 온다."""
    files = pending(applied=set())

    numbers = [int(path.name.split("_", 1)[0]) for path in files]
    assert numbers == sorted(numbers)


async def test_a_fresh_database_gets_every_migration(settings: Settings) -> None:
    """빈 집합 위에서 통과하는 검사를 만들지 않는다. 목록이 비어 있지 않은지 함께 확인한다."""
    fresh = await create_pool(settings)
    try:
        async with fresh.acquire() as conn:
            await conn.execute("DROP SCHEMA IF EXISTS ardp CASCADE")
        applied = await apply_all(fresh)

        # **개수를 고정하지 않는다.** 예전 버전은 `>= 3` 이었는데, 그것은 비어 있지 않다는 것을
        # 그때의 파일 수로 표현한 것이라 취합으로 파일이 하나가 되자 실패했다.
        # 있는 것을 전부 실행했는지가 이 테스트가 물어야 하는 질문이다.
        expected = [path.name for path in pending(applied=set())]
        assert expected, "적용할 마이그레이션이 하나도 없다"
        assert applied == expected
        assert applied == sorted(applied, key=lambda name: int(name.split("_", 1)[0]))
    finally:
        await fresh.close()


async def test_apply_all_is_safe_under_concurrent_callers(settings: Settings) -> None:
    """두 프로세스가 동시에 migrate 를 돌려도 진 쪽이 예외로 죽지 않는다.

    파일마다의 트랜잭션은 원자적이지만, 두 호출이 같은 순간에 아직 실행되지 않았다고
    보면 둘 다 같은 CREATE TABLE 을 쏘고 나중에 커밋하는 쪽이 죽는다.
    """
    first = await create_pool(settings)
    second = await create_pool(settings)
    try:
        async with first.acquire() as conn:
            await conn.execute("DROP SCHEMA IF EXISTS ardp CASCADE")

        results = await asyncio.gather(apply_all(first), apply_all(second))

        all_files = {path.name for path in pending(applied=set())}
        applied_by_either = set(results[0]) | set(results[1])
        assert applied_by_either == all_files
        assert set(results[0]) & set(results[1]) == set(), "같은 파일을 둘이 적용했다"
    finally:
        await first.close()
        await second.close()


#: 설계서의 DDL 예시를 찾는 정규식. 아키텍처 검사에서 옮겨 왔다.
_CREATE_TABLE = re.compile(
    r"CREATE TABLE (?:IF NOT EXISTS )?ardp\.(\w+)\s*\(([^;]*?)\)\s*;", re.DOTALL
)


def _documented_columns() -> dict[str, set[str]]:
    """설계서에 적혀 있는 컬럼이다."""
    design_dir = Path(__file__).resolve().parents[2] / "docs" / "design"

    found: dict[str, set[str]] = {}
    for path in sorted(design_dir.glob("*.md")):
        design = path.read_text(encoding="utf-8")
        for table, body in _CREATE_TABLE.findall(design):
            names = set()
            for line in body.splitlines():
                line = line.strip()
                if not line or line.startswith("--") or line.startswith("CONSTRAINT"):
                    continue
                names.add(line.split()[0])
            found[table] = names
    return found


async def test_the_design_document_matches_the_real_schema(pool: asyncpg.Pool) -> None:
    """**설계서를 실제 DB 와 맞춘다. 마이그레이션 파일과 맞추지 않는다.**

    이 검사는 원래 아키텍처 검사에 있었고, 설계서의 CREATE TABLE 을 마이그레이션의
    CREATE TABLE 과 글자 그대로 비교했다. 그래서 ALTER 로 바뀐 것을 못 봤다.
    실제로 `encrypted_secret` 은 005 에서 지워지고 `secret` 이 생겼는데, 검사는
    지워진 컬럼이 있다고 믿으면서 초록이었다. 설계서도 같이 틀려 있었으므로
    양쪽이 사이좋게 틀린 채로 통과했다.

    마이그레이션을 해석해서 ALTER 를 반영하는 방법도 있다. 그러면 우리가 만든 SQL
    이해와 Postgres 의 SQL 이해가 갈리는 순간 다시 거짓말을 시작한다. 못 알아본
    문법은 조용히 무시되고, 그것이 방금 겪은 실패다. **Postgres 에게 물으면
    갈릴 수가 없다.**

    `pool` 픽스처가 마이그레이션을 이미 다 적용해 두었으므로, 여기서 보는 것은
    최종 상태다.
    """
    rows = await pool.fetch(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'ardp'"
    )
    actual: dict[str, set[str]] = {}
    for row in rows:
        actual.setdefault(row["table_name"], set()).add(row["column_name"])

    documented = _documented_columns()
    assert documented, "설계서에서 DDL 블록을 찾지 못했다. 비교할 대상이 없다"

    mismatched = {}
    for table, names in documented.items():
        assert table in actual, f"설계서에만 있는 테이블이다: {table}"
        if names != actual[table]:
            mismatched[table] = {
                "설계서에만": sorted(names - actual[table]),
                "실제_DB에만": sorted(actual[table] - names),
            }

    assert mismatched == {}, f"설계서의 DDL 이 실제 스키마와 다르다: {mismatched}"


_UNDOCUMENTED = """
SELECT c.relname AS tbl, a.attname AS col
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
  JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
 WHERE n.nspname = 'ardp' AND c.relkind = 'r'
   AND c.relname LIKE 'con!_%' ESCAPE '!'
   AND col_description(c.oid, a.attnum) IS NULL
 ORDER BY 1, 2
"""


async def test_every_table_and_column_has_a_description(pool: asyncpg.Pool) -> None:
    """**설명 없는 컬럼은 ERD 에 이름만 나온다.**

    `tools/render_erd.py` 가 `obj_description` 과 `col_description` 을 읽는다.
    컬럼을 더하면서 004 에 설명을 안 적으면 아무도 모르고, 그 컬럼은 ERD 를 보는
    사람에게 이름 하나로만 남는다. 손으로 맞추는 목록은 맞춘 순간부터 낡으므로
    실제 스키마에서 빠진 것을 찾는다.
    """
    tables = [
        r["relname"]
        for r in await pool.fetch(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
            " WHERE n.nspname = 'ardp' AND c.relkind = 'r'"
            " AND c.relname LIKE 'con!_%' ESCAPE '!'"
            " AND obj_description(c.oid) IS NULL"
        )
    ]
    assert tables == [], f"설명 없는 표: {tables}. schema/004_comments.sql 에 더한다"

    columns = [f"{r['tbl']}.{r['col']}" for r in await pool.fetch(_UNDOCUMENTED)]
    assert columns == [], f"설명 없는 컬럼: {columns}. schema/004_comments.sql 에 더한다"


async def test_there_are_descriptions_to_check(pool: asyncpg.Pool) -> None:
    """빈 집합 위에서 통과하지 않게 한다. 표를 하나도 못 찾으면 위 검사는 무의미하다."""
    n = await pool.fetchval(
        "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'ardp' AND c.relkind = 'r' AND c.relname LIKE 'con!_%' ESCAPE '!'"
    )
    assert n >= 5, f"con_ 표를 {n}개밖에 못 찾았다. 검사가 헛돌고 있다"
