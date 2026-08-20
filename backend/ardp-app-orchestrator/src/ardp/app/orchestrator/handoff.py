"""봉투 보관소 — `dagster` DB 의 테이블 하나.

`io_manager.py` 가 «무엇을 나르는가»를 정하고, 여기는 «어디에 두는가»만 안다.
SQL 이 세 줄뿐인 이유가 그것이다 — 규칙이 여기 생기면 IOManager 를 읽어도
동작을 알 수 없게 된다.

── 왜 `ardp` DB 가 아니라 `dagster` DB 인가 ────────────────────────
봉투는 오케스트레이션이 자기 단계를 잇기 위한 «운반 수단»이다. 제품 데이터가
아니므로 제품 DB 에 두지 않는다. 엔진을 바꾸기로 하면 `dagster` DB 를 통째로
버리게 되는데, 그때 같이 사라져야 하는 것이 정확히 이것이다.

── 정리가 «필요하다»고 적어 두는 이유 ──────────────────────────────
런이 끝나면 그 봉투는 아무도 보지 않는다. 지우지 않으면 테이블이 런 수만큼 는다.
「언젠가 문제가 될 것」을 주석으로만 남기면 그 언젠가는 장애로 온다. 그래서
`forget(run_id)` 를 같이 두고, 런 종료 센서가 그것을 부른다.
"""

from __future__ import annotations

import threading

import psycopg
from psycopg_pool import ConnectionPool
from pydantic_settings import BaseSettings, SettingsConfigDict

SCHEMA_SQL = """
-- 자산·op 사이의 핸드오프. 런 하나가 끝나면 그 런의 행은 쓸모가 없다.
CREATE TABLE IF NOT EXISTS handoff (
    run_id     text NOT NULL,
    slot       text NOT NULL,
    body       bytea NOT NULL,
    written_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, slot)
);

-- 정리는 런 단위로 지운다. 그래서 인덱스도 런 기준이다.
CREATE INDEX IF NOT EXISTS handoff_by_run ON handoff (run_id);
"""


class HandoffSettings(BaseSettings):
    """`dagster` DB 의 주소. 소스는 루트 `.env` 하나다 (ADR 0004)."""

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    #: **기본값을 두지 않는다** — 코드에 박힌 접속 정보가 되고, 키를 빠뜨려도
    #: 조용히 뜬다. 그것은 로컬에서만 도는 상태다 (규칙 2).
    dagster_pg_dsn: str


class HandoffMissing(KeyError):
    """앞 단계의 봉투가 없다. **빈 값으로 넘어가지 않는다.**

    없는 것을 빈 매니페스트로 돌려주면 뒤 단계가 «입력이 비었다»로 읽고 조용히
    아무것도 안 한 채 성공한다. 그 사실은 산출물이 빈 것을 누가 볼 때까지 안 드러난다.
    """


class HandoffStore:
    """테이블 하나에 대한 얇은 겹. 풀은 프로세스당 하나다."""

    _shared: HandoffStore | None = None
    _lock = threading.Lock()

    def __init__(self, dsn: str | None = None) -> None:
        self._dsn = dsn or HandoffSettings().dagster_pg_dsn
        self._pool = ConnectionPool(self._dsn, min_size=1, max_size=8, open=True)
        self.ensure_schema()

    @classmethod
    def shared(cls, dsn: str | None = None) -> HandoffStore:
        """IOManager 는 요청마다 새로 만들어진다. 풀까지 새로 만들면 연결이 폭발한다."""
        with cls._lock:
            if cls._shared is None:
                cls._shared = cls(dsn)
            return cls._shared

    def ensure_schema(self) -> None:
        with self._pool.connection() as conn:
            conn.execute(SCHEMA_SQL)

    def put(self, run_id: str, slot: str, body: bytes) -> None:
        """같은 자리에 두 번 쓰는 것은 «재시도»다. 실패가 아니다."""
        with self._pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO handoff (run_id, slot, body) VALUES (%s, %s, %s)
                ON CONFLICT (run_id, slot) DO UPDATE
                    SET body = EXCLUDED.body, written_at = now()
                """,
                (run_id, slot, psycopg.Binary(body)),
            )

    def get(self, run_id: str, slot: str) -> bytes:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT body FROM handoff WHERE run_id = %s AND slot = %s", (run_id, slot)
            ).fetchone()
        if row is None:
            raise HandoffMissing(
                f"{run_id}/{slot}: 앞 단계의 봉투가 없다 — 그 단계가 돌지 않았거나 이미 정리됐다"
            )
        return bytes(row[0])

    def forget(self, run_id: str) -> int:
        """런 하나의 봉투를 지운다."""
        with self._pool.connection() as conn:
            cursor = conn.execute("DELETE FROM handoff WHERE run_id = %s", (run_id,))
        return cursor.rowcount

    def prune(self, older_than_hours: int) -> int:
        """오래된 봉투를 지운다. **지우지 않으면 테이블이 런 수만큼 는다.**

        런 종료를 «듣고» 지우지 않고 나이로 지우는 이유: 성공·실패·취소·유실된 런이
        전부 같은 방식으로 정리된다. 종료 이벤트에 기대면 이벤트가 오지 않은 런의
        봉투가 영원히 남고, 그런 런이야말로 가장 흔한 쪽이다.
        """
        with self._pool.connection() as conn:
            cursor = conn.execute(
                "DELETE FROM handoff WHERE written_at < now() - make_interval(hours => %s)",
                (older_than_hours,),
            )
        return cursor.rowcount

    def close(self) -> None:
        self._pool.close()


__all__ = ["SCHEMA_SQL", "HandoffMissing", "HandoffSettings", "HandoffStore"]
