"""`migrate` 를 몇 번 돌려도 카탈로그가 한 벌이다.

2026-09-03 개발서버에서 compose 가 `up` 마다 `migrate` 를 돌려 컴포넌트가 13번
쌓였고, `Transitions.module()` 이 run 과 다른 module_id 를 집어 제출이 0건이 됐다.
그 사고를 실제 Postgres 로 재현하고 막는다.
"""

from __future__ import annotations

import psycopg
from ardp_handler.__main__ import apply_pending
from ardp_handler.stages.table import COMPONENT_NAMES, PIPELINE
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
        conn.execute(init.read_text(encoding="utf-8"))
        # 006 이 아직 안 돌았으므로 여기서는 옛 이름이다. 이 검사만 옛 이름을 말한다.
        #: 001 이 넣는 수는 «그때의» 컴포넌트 수다 — 지금 수(`COMPONENT_NAMES`)는 014 가
        #: 하나를 더한 값이라 다르다. 001 이 실제로 넣은 수를 세어 기준으로 삼는다.
        seeded = conn.execute("SELECT count(*) AS n FROM ardp.component").fetchone()["n"]
        for _ in range(2):
            conn.execute(init.read_text(encoding="utf-8"))
        conn.commit()
        stacked = conn.execute("SELECT count(*) AS n FROM ardp.component").fetchone()["n"]
        assert stacked == 3 * seeded, "중복이 실제로 쌓였는지부터 본다"
        first_connector_main = conn.execute(
            "SELECT min(m.module_id) AS id FROM ardp.component_module m"
            " JOIN ardp.component c USING (component_id)"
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
    from ardp_handler.__main__ import SCHEMA_DIR

    return sorted(p for p in SCHEMA_DIR.iterdir() if p.name.endswith(".sql"))


def test_a_pre_record_db_with_005_applied_is_baselined_not_rerun(postgres_dsn: str) -> None:
    """기록 표가 없던 시절에 001~005 까지 돈 DB. 개발서버가 이랬다 (2026-09-07).

    001 을 다시 돌리면 005 의 유니크 인덱스에 걸려 `migrate` 가 매번 죽는다.
    새 `migrate` 는 그 다섯을 «기록만» 하고 그 뒤 파일부터 적용해야 한다.
    """
    from ardp_handler.__main__ import _MIGRATIONS, _PRE_RECORD_SCRIPTS

    conn = _fresh(postgres_dsn)
    try:
        pre_record = [p for p in _sql_files() if p.name in _PRE_RECORD_SCRIPTS]
        assert len(pre_record) == len(_PRE_RECORD_SCRIPTS), "기록 표 이전 파일이 사라졌다"
        for path in pre_record:
            conn.execute(path.read_text(encoding="utf-8"))
        conn.commit()
        before = conn.execute("SELECT count(*) AS n FROM ardp.component").fetchone()["n"]

        applied = apply_pending(conn)

        assert applied, "적용된 것이 하나도 없다 — 006 이 돌았어야 한다"
        assert not set(applied) & set(_PRE_RECORD_SCRIPTS), "기록만 해야 할 파일을 다시 돌렸다"
        #: 001 을 다시 돌렸으면 중복이 쌓였을 것이다. 끝 상태는 «지금» 컴포넌트 수 —
        #: 001~005 가 넣은 수(`before`)에 014 가 하나를 더한다.
        assert _counts(conn)[0] == len(COMPONENT_NAMES)
        assert before < len(COMPONENT_NAMES)
        recorded = {
            r["filename"] for r in conn.execute(f"SELECT filename FROM {_MIGRATIONS}").fetchall()
        }
        assert recorded == {p.name for p in _sql_files()}
        assert apply_pending(conn) == [], "두 번째 호출이 파일을 다시 적용했다"
    finally:
        conn.close()


def test_a_broken_file_is_rolled_back_and_named(postgres_dsn: str, tmp_path, monkeypatch) -> None:
    """파일 하나가 실패하면 그 파일의 변경을 되돌리고 «어느 파일»인지 말한다.

    실패한 트랜잭션 위에서 unlock 을 돌리면 `InFailedSqlTransaction` 이 진짜 원인을
    가린다 (2026-09-07 개발서버). 잠금이 풀리는지까지 다른 연결로 본다.
    """
    import ardp_handler.__main__ as main
    from ardp_handler.__main__ import MigrationFailed

    good = tmp_path / "001_good.sql"
    good.write_text("CREATE TABLE ardp.orc_probe (id int)", encoding="utf-8")
    bad = tmp_path / "002_bad.sql"
    bad.write_text(
        "CREATE TABLE ardp.orc_half (id int); INSERT INTO ardp.orc_nowhere VALUES (1)",
        encoding="utf-8",
    )
    monkeypatch.setattr(main, "SCHEMA_DIR", tmp_path)

    conn = _fresh(postgres_dsn)
    try:
        try:
            apply_pending(conn)
        except MigrationFailed as exc:
            assert exc.filename == "002_bad.sql"
            assert isinstance(exc.__cause__, psycopg.errors.UndefinedTable)
        else:
            raise AssertionError("깨진 파일이 통과했다")

        assert conn.execute("SELECT to_regclass('ardp.orc_probe')").fetchone()["to_regclass"], (
            "앞서 성공한 파일은 남아야 한다"
        )
        assert (
            conn.execute("SELECT to_regclass('ardp.orc_half')").fetchone()["to_regclass"] is None
        ), "실패한 파일의 앞부분이 남았다 — 파일 하나가 한 트랜잭션이어야 한다"

        recorded = [
            r["filename"]
            for r in conn.execute(f"SELECT filename FROM {main._MIGRATIONS}").fetchall()
        ]
        assert recorded == ["001_good.sql"]

        # 잠금이 풀렸는가 — 다른 연결이 곧바로 잡을 수 있어야 한다.
        other = psycopg.connect(postgres_dsn, row_factory=dict_row)
        try:
            got = other.execute(
                "SELECT pg_try_advisory_lock(%s) AS ok", (main._LOCK_KEY,)
            ).fetchone()
            assert got["ok"], "실패 뒤에 advisory lock 이 잡힌 채 남았다"
            other.execute("SELECT pg_advisory_unlock(%s)", (main._LOCK_KEY,))
        finally:
            other.close()
    finally:
        conn.close()
