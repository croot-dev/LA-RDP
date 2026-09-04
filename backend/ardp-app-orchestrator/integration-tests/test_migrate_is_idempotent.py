"""`migrate` 를 몇 번 돌려도 카탈로그가 한 벌이다.

2026-09-03 개발서버에서 compose 가 `up` 마다 `migrate` 를 돌려 컴포넌트가 13번
쌓였고, `Transitions.module()` 이 run 과 다른 module_id 를 집어 제출이 0건이 됐다.
그 사고를 실제 Postgres 로 재현하고 막는다.
"""

from __future__ import annotations

import psycopg
from ardp_app_orchestrator.__main__ import apply_pending
from ardp_app_orchestrator.stages.table import COMPONENT_NAMES, PIPELINE
from psycopg.rows import dict_row


def _counts(conn: psycopg.Connection) -> tuple[int, int]:
    components = conn.execute("SELECT count(*) AS n FROM ardp.orc_component").fetchone()["n"]
    modules = conn.execute("SELECT count(*) AS n FROM ardp.orc_component_module").fetchone()["n"]
    return int(components), int(modules)


def _fresh(postgres_dsn: str) -> psycopg.Connection:
    conn = psycopg.connect(postgres_dsn, row_factory=dict_row, autocommit=False)
    conn.execute("DROP SCHEMA IF EXISTS ardp CASCADE")
    conn.commit()
    return conn


def test_running_migrate_twice_leaves_one_catalog(postgres_dsn: str) -> None:
    conn = _fresh(postgres_dsn)
    try:
        first = apply_pending(conn)
        assert first, "빈 집합 위에서 통과하는 검사가 되면 안 된다"
        once = _counts(conn)

        second = apply_pending(conn)

        assert second == [], "두 번째 호출이 파일을 다시 적용했다"
        assert _counts(conn) == once
        assert once[0] == len(COMPONENT_NAMES)
        assert once[1] >= len({(s.component_nm, s.module_nm) for s in PIPELINE})
    finally:
        conn.close()


def test_an_already_duplicated_catalog_is_folded_to_the_first_rows(postgres_dsn: str) -> None:
    """기록 표가 없던 시절의 DB. 001 이 여러 번 돌아 중복이 쌓인 상태를 재현한다.

    새 `migrate` 가 그 위에서 돌면 005 가 이름마다 첫 행만 남기고, 그 뒤로는 유니크
    인덱스가 두 줄을 막는다. run 이 가리키는 첫 행이 살아남는지까지 본다.
    """
    conn = _fresh(postgres_dsn)
    try:
        init = next(p for p in _sql_files() if p.name.startswith("001_"))
        for _ in range(3):
            conn.execute(init.read_text(encoding="utf-8"))
        conn.commit()
        assert _counts(conn)[0] == 3 * len(COMPONENT_NAMES), "중복이 실제로 쌓였는지부터 본다"
        first_connector_main = conn.execute(
            "SELECT min(m.module_id) AS id FROM ardp.orc_component_module m"
            " JOIN ardp.orc_component c USING (component_id)"
            " WHERE c.component_nm = 'ardp-connector' AND m.module_nm = 'main'"
        ).fetchone()["id"]

        apply_pending(conn)

        assert _counts(conn)[0] == len(COMPONENT_NAMES)
        survivor = conn.execute(
            "SELECT m.module_id AS id FROM ardp.orc_component_module m"
            " JOIN ardp.orc_component c USING (component_id)"
            " WHERE c.component_nm = 'ardp-connector' AND m.module_nm = 'main'"
        ).fetchall()
        assert [r["id"] for r in survivor] == [first_connector_main]

        # 유니크 인덱스가 실제로 막는지. 같은 이름을 또 넣으면 실패해야 한다.
        try:
            conn.execute(
                "INSERT INTO ardp.orc_component (component_nm, owner, description)"
                " VALUES ('ardp-connector', 'ours', '중복')"
            )
        except psycopg.errors.UniqueViolation:
            conn.rollback()
        else:
            raise AssertionError("같은 이름의 컴포넌트가 두 줄이 됐다")
    finally:
        conn.close()


def _sql_files():
    from ardp_app_orchestrator.__main__ import SCHEMA_DIR

    return sorted(p for p in SCHEMA_DIR.iterdir() if p.name.endswith(".sql"))
