"""parent_cd 컬럼 없이 비활성 부모와 분류 경계를 포함하는 하위 검색."""

from ardp_governance import domain_scope
from psycopg.rows import dict_row


def test_scope_uses_registered_codes_including_disabled_parents(domain_db, monkeypatch):
    conn, table = domain_db
    conn.row_factory = dict_row
    codes = [
        "IND-A",
        "IND-01",
        "IND-011",
        "IND-0111",
        "IND-01110",
        "IND-B",
        "IND-05",
        "TEC-1",
        "TEC-1001",
        "TEC-100101",
        "BFN-01",
        "BFN-0101",
        "BFN-010101",
        "CUSTOM-root",
        "CUSTOM-root-looking-code",
        "IND-01-extra",
    ]
    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO {table} (domain_cd, domain_nm, description) VALUES (%s, 'Test', '')",
            [(code,) for code in codes],
        )
    conn.execute(f"UPDATE {table} SET is_enabled = false WHERE domain_cd = 'IND-01'")
    monkeypatch.setattr(domain_scope, "_DOMAIN_CODES_SQL", f"SELECT domain_cd FROM {table}")

    def scope(code):
        return set(domain_scope.subtree_codes(conn, code))

    assert scope("IND-A") == {"IND-A", "IND-01", "IND-011", "IND-0111", "IND-01110"}
    assert scope("IND-B") == {"IND-B", "IND-05"}
    assert scope("TEC-1") == {"TEC-1", "TEC-1001", "TEC-100101"}
    assert scope("BFN-01") == {"BFN-01", "BFN-0101", "BFN-010101"}
    assert scope("CUSTOM-root") == {"CUSTOM-root"}
    assert scope("unknown") == {"unknown"}
    assert scope("root' OR TRUE --") == {"root' OR TRUE --"}
    conn.execute(f"DELETE FROM {table} WHERE domain_cd = 'IND-0111'")
    assert "IND-01110" not in scope("IND-A")
