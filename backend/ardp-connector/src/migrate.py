"""`schema/` 의 번호 붙은 .sql 마이그레이션을 번호 순서대로 적용한다.

DDL 을 파이썬 문자열에 넣지 않는다. 리뷰할 때 스키마 변경이 diff 로 보여야 하기 때문이다. 되돌리기
(down) 마이그레이션은 데이터를 잃기 쉬워 만들지 않고, 되돌릴 일이 생기면 새 마이그레이션을 추가한다.
"""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path

import asyncpg

#: 마이그레이션 파일 위치는 휠에서는 패키지 안 `src/schema`, 소스 트리에서는 컴포넌트 루트 `schema/`
#: 이므로 둘 다 확인한다. 저장소 구조를 가정한 `parents[N]` 계산 대신 `importlib.resources` 를 쓴다.
#: 두 위치 모두 없으면 `pending` 이 예외를 내 스키마 없이 기동하지 않게 한다.
_PKG = files(__package__)
SCHEMA_DIR = Path(str(_PKG)) / "schema"
if not SCHEMA_DIR.is_dir():
    SCHEMA_DIR = Path(str(_PKG)).parent / "schema"

#: 마이그레이션 advisory lock 키다. 값을 바꾸면 이전 버전과 새 버전 프로세스가 서로 다른 락을
#: 잡아 동시에 마이그레이션을 실행할 수 있으므로 고정한다.
_LOCK_KEY = 8110_0001

#: 마이그레이션 적용 기록 테이블이다. `ardp` 스키마를 오케스트레이터(`ardp.orc_migrations`)와 함께
#: 쓰므로 `con_` 접두사를 붙인다. 쿼리에는 이 상수를 f-string 으로 넣지 않고 이름을 직접 적는다.
#: 넣으면 ruff S608 을 억제해야 하고, 그 억제가 이후 실제로 조립된 쿼리의 경고까지 가리기 때문이다.
_MIGRATIONS = "ardp.con_migrations"

#: 이전 이름의 기록 테이블을 CREATE 보다 먼저 새 이름으로 바꾼다. 003 에서 바꾸면 CREATE 가 빈 새
#: 테이블을 먼저 만들어 001 부터 다시 실행되기 때문이다. 이미 바꾼 DB 와 새 DB 에서는 아무 일도 하지
#: 않는다.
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
    """`001_foo.sql` 에서 번호 1 을 꺼낸다.

    문자열로 정렬하면 자릿수가 다를 때 순서가 틀리기 때문이다.
    """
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
    """적용하지 않은 마이그레이션을 번호 순서대로 실행하고 실행한 파일 이름을 반환한다.

    파일마다 한 트랜잭션으로 실행한다. 동시 호출은 세션 advisory lock 으로 순서대로 실행한다.
    트랜잭션 락은 파일 하나가 끝나면 풀리기 때문이다.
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
            # 락을 풀지 않으면 다음 배포의 마이그레이션이 이 세션이 끊길 때까지 기다린다.
            await lock_conn.execute("SELECT pg_advisory_unlock($1)", _LOCK_KEY)
