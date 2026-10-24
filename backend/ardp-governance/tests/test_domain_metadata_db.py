"""부모 관계 마이그레이션과 개발 중 적용했던 컬럼의 제거 경로를 검증한다.

이 파일의 domain_axis·domain_nm_en은 이전 스키마를 재현하기 위한 값이다.
현재 스키마나 API가 두 컬럼을 요구한다는 뜻이 아니다. 모든 변경은 롤백한다.
"""

from pathlib import Path

import psycopg
import pytest

SCHEMA = Path(__file__).resolve().parents[1] / "schema"


@pytest.fixture
def database(domain_db):
    conn, table = domain_db
    conn.execute(
        (SCHEMA / "010_domain_classification.sql")
        .read_text(encoding="utf-8")
        .replace("ardp.gov_domain", table)
    )
    return domain_db


@pytest.fixture
def migration_sql(database):
    _, table = database
    return (
        (SCHEMA / "013_domain_metadata.sql")
        .read_text(encoding="utf-8")
        .replace("ardp.gov_domain", table)
    )


def test_parent_seed_preserves_existing_fields_and_replays_without_updates(database, migration_sql):
    conn, table = database
    before = conn.execute(f"SELECT * FROM {table} ORDER BY domain_cd").fetchall()
    conn.execute(migration_sql)
    assert conn.execute(f"SELECT count(parent_cd) FROM {table}").fetchone() == (3070,)
    assert conn.execute(f"SELECT parent_cd FROM {table} WHERE domain_cd = 'IND-01'").fetchone() == (
        "IND-A",
    )
    assert conn.execute(
        f"SELECT parent_cd FROM {table} WHERE domain_cd = 'TEC-100101'"
    ).fetchone() == ("TEC-1001",)
    assert conn.execute(f"SELECT * FROM {table} WHERE parent_cd IS NULL").rowcount == 53
    assert (
        conn.execute(
            f"SELECT domain_cd, domain_nm, description, is_enabled FROM {table} ORDER BY domain_cd"
        ).fetchall()
        == before
    )
    original = conn.execute(f"SELECT *, ctid::text FROM {table} ORDER BY domain_cd").fetchall()
    conn.execute(migration_sql)
    assert (
        conn.execute(f"SELECT *, ctid::text FROM {table} ORDER BY domain_cd").fetchall() == original
    )
    # FK checks existence; CHECK rejects cross-prefix and self-parent links.
    for parent, error in [
        ("IND-missing", psycopg.errors.ForeignKeyViolation),
        ("TEC-1", psycopg.errors.CheckViolation),
        ("IND-01", psycopg.errors.CheckViolation),
    ]:
        with pytest.raises(error), conn.transaction():
            conn.execute(f"UPDATE {table} SET parent_cd = %s WHERE domain_cd = 'IND-01'", (parent,))


def test_metadata_rejects_missing_source_code(database, migration_sql):
    conn, table = database
    conn.execute(f"DELETE FROM {table} WHERE domain_cd = 'IND-A'")
    with pytest.raises(psycopg.errors.RaiseException, match="do not match"), conn.transaction():
        conn.execute(migration_sql)


@pytest.mark.parametrize("with_axis", [False, True])
def test_upgrade_removes_unused_columns_preserving_parents(database, migration_sql, with_axis):
    conn, table = database
    conn.execute(migration_sql)
    before = conn.execute(f"SELECT * FROM {table} ORDER BY domain_cd").fetchall()
    conn.execute(f"ALTER TABLE {table} ADD COLUMN domain_nm_en text DEFAULT 'Former English name'")
    if with_axis:
        # Reproduce the previous local schema with its axis column and composite FK.
        conn.execute(f"ALTER TABLE {table} ADD COLUMN domain_axis text")
        conn.execute(f"UPDATE {table} SET domain_axis = split_part(domain_cd, '-', 1)")
        conn.execute(f"ALTER TABLE {table} DROP CONSTRAINT gov_domain_parent_fkey")
        conn.execute(f"ALTER TABLE {table} DROP CONSTRAINT gov_domain_parent_check")
        conn.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT gov_domain_axis_code_key"
            " UNIQUE (domain_axis, domain_cd)"
        )
        conn.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT gov_domain_parent_fkey"
            f" FOREIGN KEY (domain_axis, parent_cd) REFERENCES {table} (domain_axis, domain_cd)"
        )
        conn.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT gov_domain_parent_check"
            " CHECK (parent_cd IS NULL OR (domain_axis IS NOT NULL AND parent_cd <> domain_cd))"
        )
    conn.execute(migration_sql)
    assert conn.execute(f"SELECT * FROM {table} ORDER BY domain_cd").fetchall() == before
    assert (
        conn.execute(
            "SELECT count(*) FROM pg_attribute WHERE attrelid = %s::regclass"
            " AND attname IN ('domain_axis', 'domain_nm_en') AND NOT attisdropped",
            (table,),
        ).fetchone()[0]
        == 0
    )
