"""번호 매긴 .sql 을 순서대로 적용한다.

DDL 을 파이썬 문자열에 넣지 않는 이유는 스키마 변경이 diff 에 드러나지 않아서,
리뷰할 때 무엇이 바뀌었는지 읽을 수 없게 되기 때문이다.

down(되돌리기)은 만들지 않는다. 운영에서 되돌리는 마이그레이션은 거의 언제나
데이터를 잃고, 그 사실은 되돌린 뒤에 안다. 되돌릴 일이 생기면 앞으로 가는 새 파일을 쓴다.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import asyncpg

#: DDL 이 놓이는 자리는 둘이다. 휠에서는 `force-include` 가 패키지 안으로 싣고
#: (`src/schema`), 소스 트리에서는 컴포넌트 루트의 `schema/` 가 정본이다.
#: 그래서 둘 다 본다.
#:
#: 기준을 `importlib.resources` 로 잡는 이유는 리포 구조를 가정한 `parents[N]`
#: 계산이 네이티브 아티팩트에서 깨지기 때문이다 (루트 `test_08`). `__package__`
#: 를 쓰는 것은 이름을 박지 않기 위해서다.
#:
#: **자리가 둘 다 아니면 시끄럽게 죽는다.** 아래 `pending` 이 폴더부터 확인한다.
#: 확인이 없으면 없는 폴더에서 빈 목록이 나오고, 그것은 적용할 파일이 없는 상태와
#: 구분되지 않는다. 스키마 없이 서비스가 뜨는 것이 그 조용함의 값이다.
_PKG = files(__package__)
SCHEMA_DIR = Path(str(_PKG)) / "schema"
if not SCHEMA_DIR.is_dir():
    SCHEMA_DIR = Path(str(_PKG)).parent / "schema"

#: 이 서비스의 마이그레이션 락 하나다. 숫자는 아무 값이나 되지만 고정되어야 한다.
#: 바뀌면 옛 프로세스와 새 프로세스가 다른 자물쇠를 잡고 서로를 못 본다.
_LOCK_KEY = 8110_0001

#: 적용 기록 표. 이름이 `con_` 을 받은 것은 `ardp` 스키마를 오케스트레이터와
#: 나눠 쓰기 때문이다 (003 참고). 저쪽은 `ardp.orc_migrations` 다.
#:
#: 아래 두 쿼리는 이 상수를 f-string 으로 끼우지 않고 이름을 그대로 적는다.
#: 상수라 주입 위험은 없지만, 그렇게 쓰면 ruff 의 S608 을 끄게 되고 그 억제는
#: 다음에 진짜 조립된 쿼리가 들어올 때도 조용하다.
_MIGRATIONS = "ardp.con_migrations"

#: 옛 이름의 기록 표를 아래 CREATE 보다 먼저 바꾼다. 이것을 003 에 두면 순서가 꼬인다 —
#: 아래 CREATE 가 새 이름의 빈 표를 만들고, 기록이 빈 것으로 보여 001 부터 다시 돈다.
#: 이미 옮긴 DB 와 새 DB 에서는 IF 가 거짓이라 아무 일도 하지 않는다.
_BOOTSTRAP = f"""
CREATE SCHEMA IF NOT EXISTS ardp;
DO $$ BEGIN
  IF to_regclass('{_MIGRATIONS}') IS NULL THEN
    ALTER TABLE IF EXISTS ardp.schema_migrations RENAME TO con_migrations;
    ALTER TABLE IF EXISTS ardp.con_migrations
      RENAME CONSTRAINT schema_migrations_pkey TO con_migrations_pkey;
  END IF;
END $$;
CREATE TABLE IF NOT EXISTS {_MIGRATIONS} (
    filename    text        PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
"""


def _number_of(path: Path) -> int:
    """001_foo.sql 을 1 로 바꾼다. **문자열 정렬을 쓰지 않는다.** 010 이 002 앞에 오기 때문이다."""
    try:
        return int(path.name.split("_", 1)[0])
    except ValueError as exc:
        raise ValueError(f"마이그레이션 파일명이 번호로 시작하지 않는다: {path.name}") from exc


def pending(applied: set[str]) -> list[Path]:
    if not SCHEMA_DIR.is_dir():
        raise FileNotFoundError(
            f"DDL 폴더가 없다: {SCHEMA_DIR}. `schema/` 는 패키지 밖에 있고 "
            f"이미지에는 Dockerfile 이 따로 싣는다 — COPY 가 빠졌는지 확인한다"
        )
    found = [p for p in SCHEMA_DIR.glob("*.sql") if p.name not in applied]
    return sorted(found, key=_number_of)


async def apply_all(pool: asyncpg.Pool) -> list[str]:
    """아직 안 돌린 것만 번호 순서대로. **파일 하나가 한 트랜잭션이다.**

    실행한 파일 이름을 반환한다. 두 번째 호출은 빈 목록을 반환한다(멱등).

    **동시 호출은 advisory lock 으로 줄 세운다.** 파일 하나의 트랜잭션은 원자적이어도,
    두 프로세스가 같은 순간에 아직 실행되지 않았다고 판단하면 둘 다 같은 CREATE TABLE 을
    실행하고, 나중에 커밋하는 쪽이 실패한다. 세션 락(`pg_advisory_lock`)을 쓴다. 트랜잭션 락은
    트랜잭션이 끝나는 순간 풀리는데, 여기는 여러 트랜잭션에 걸쳐 잡고 있어야 한다.
    """
    async with pool.acquire() as lock_conn:
        await lock_conn.execute("SELECT pg_advisory_lock($1)", _LOCK_KEY)
        try:
            async with pool.acquire() as conn:
                await conn.execute(_BOOTSTRAP)
                rows = await conn.fetch("SELECT filename FROM ardp.con_migrations")
                applied = {row["filename"] for row in rows}

            done: list[str] = []
            for path in pending(applied):
                sql = path.read_text(encoding="utf-8")
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute(sql)
                    await conn.execute(
                        "INSERT INTO ardp.con_migrations (filename) VALUES ($1)",
                        path.name,
                    )
                done.append(path.name)
            return done
        finally:
            # 안 놓으면 다음 배포가 이 세션이 끊길 때까지 영원히 기다린다.
            await lock_conn.execute("SELECT pg_advisory_unlock($1)", _LOCK_KEY)
