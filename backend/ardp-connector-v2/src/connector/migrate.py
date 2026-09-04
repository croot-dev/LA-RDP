"""번호 매긴 .sql 을 순서대로 적용한다.

DDL 을 파이썬 문자열에 넣지 않는 이유는 스키마 변경이 diff 에 드러나지 않아서,
리뷰할 때 무엇이 바뀌었는지 읽을 수 없게 되기 때문이다.

down(되돌리기)은 만들지 않는다. 운영에서 되돌리는 마이그레이션은 거의 언제나
데이터를 잃고, 그 사실은 되돌린 뒤에 안다. 되돌릴 일이 생기면 앞으로 가는 새 파일을 쓴다.
"""

from __future__ import annotations

from importlib.resources import files
from importlib.resources.abc import Traversable

import asyncpg

#: DDL 은 패키지 안에 있고 이미지에 함께 실린다. 배포 전에 이 이미지로 실행한다.
#:
#: **`Path(__file__)` 로 폴더를 거슬러 올라가지 않는다.** 그 계산은 소스 트리의
#: 배치를 가정하는 것이라, 휠로 설치된 뒤에는 그 자리에 아무것도 없다.
#: `importlib.resources` 는 패키지 안의 자원으로 찾기 때문에 설치 형태를 타지 않는다.
#: .sql 이 휠에 실리는 것은 `pyproject.toml` 의 `packages = ["src/connector"]` 하나로
#: 이미 보장된다. hatchling 은 패키지 폴더 안의 파일을 확장자로 가리지 않는다.
SCHEMA_DIR = files("connector") / "schema"

#: 이 서비스의 마이그레이션 락 하나다. 숫자는 아무 값이나 되지만 고정되어야 한다.
#: 바뀌면 옛 프로세스와 새 프로세스가 다른 자물쇠를 잡고 서로를 못 본다.
_LOCK_KEY = 8110_0001

_BOOTSTRAP = """
CREATE SCHEMA IF NOT EXISTS ardp;
CREATE TABLE IF NOT EXISTS ardp.schema_migrations (
    filename    text        PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
"""


def _number_of(path: Traversable) -> int:
    """001_foo.sql 을 1 로 바꾼다. **문자열 정렬을 쓰지 않는다.** 010 이 002 앞에 오기 때문이다."""
    try:
        return int(path.name.split("_", 1)[0])
    except ValueError as exc:
        raise ValueError(f"마이그레이션 파일명이 번호로 시작하지 않는다: {path.name}") from exc


def pending(applied: set[str]) -> list[Traversable]:
    #: `Traversable` 에는 glob 이 없다. iterdir 로 순회하며 확장자를 직접 확인한다.
    found = [p for p in SCHEMA_DIR.iterdir() if p.name.endswith(".sql") and p.name not in applied]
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
                rows = await conn.fetch("SELECT filename FROM ardp.schema_migrations")
                applied = {row["filename"] for row in rows}

            done: list[str] = []
            for path in pending(applied):
                sql = path.read_text(encoding="utf-8")
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute(sql)
                    await conn.execute(
                        "INSERT INTO ardp.schema_migrations (filename) VALUES ($1)",
                        path.name,
                    )
                done.append(path.name)
            return done
        finally:
            # 안 놓으면 다음 배포가 이 세션이 끊길 때까지 영원히 기다린다.
            await lock_conn.execute("SELECT pg_advisory_unlock($1)", _LOCK_KEY)
