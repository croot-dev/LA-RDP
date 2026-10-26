"""컬럼이 없거나 이전 부모 스키마가 남은 DB 모두 정리하며 도메인 데이터는 보존한다."""

from pathlib import Path

import pytest

SCHEMA = Path(__file__).resolve().parents[1] / "schema"


@pytest.mark.parametrize("previous", ["none", "parent", "axis"])
def test_drop_derived_columns_preserves_records_and_is_replayable(domain_db, previous):
    conn, table = domain_db
    conn.execute(
        (SCHEMA / "010_domain_classification.sql")
        .read_text(encoding="utf-8")
        .replace("ardp.gov_domain", table)
    )
    conn.execute(f"UPDATE {table} SET is_enabled = false WHERE domain_cd = 'IND-01'")
    before = conn.execute(f"SELECT *, ctid::text FROM {table} ORDER BY domain_cd").fetchall()
    if previous != "none":
        conn.execute(f"ALTER TABLE {table} ADD COLUMN parent_cd text")
        conn.execute(f"ALTER TABLE {table} ADD COLUMN domain_nm_en text")
        conn.execute(f"CREATE INDEX gov_domain_parent_idx ON {table} (parent_cd)")
        if previous == "axis":
            conn.execute(f"ALTER TABLE {table} ADD COLUMN domain_axis text")
            conn.execute(
                f"ALTER TABLE {table} ADD CONSTRAINT gov_domain_axis_code_key"
                " UNIQUE (domain_axis, domain_cd)"
            )
            conn.execute(
                f"ALTER TABLE {table} ADD CONSTRAINT gov_domain_parent_fkey"
                f" FOREIGN KEY (domain_axis, parent_cd) REFERENCES {table}"
                " (domain_axis, domain_cd)"
            )
        else:
            conn.execute(
                f"ALTER TABLE {table} ADD CONSTRAINT gov_domain_parent_fkey"
                f" FOREIGN KEY (parent_cd) REFERENCES {table} (domain_cd)"
            )
        conn.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT gov_domain_parent_check"
            " CHECK (parent_cd IS NULL OR parent_cd <> domain_cd)"
        )
    sql = (
        (SCHEMA / "014_drop_domain_parent.sql")
        .read_text(encoding="utf-8")
        .replace("ardp.gov_domain", table)
    )
    for _ in range(2):
        conn.execute(sql)
        assert (
            conn.execute(f"SELECT *, ctid::text FROM {table} ORDER BY domain_cd").fetchall()
            == before
        )
        assert conn.execute(
            "SELECT count(*) FROM pg_attribute WHERE attrelid = %s::regclass"
            " AND attname IN ('parent_cd', 'domain_axis', 'domain_nm_en') AND NOT attisdropped",
            (table,),
        ).fetchone() == (0,)
