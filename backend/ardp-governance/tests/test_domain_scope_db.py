"""저장된 부모 관계를 따르는 하위 조회. 격리 스키마의 모든 변경은 롤백한다."""

from ardp_governance.domain_scope import DOMAIN_SCOPE_SQL


def test_subtree_uses_explicit_links_including_irregular_codes_and_terminates_cycles(domain_db):
    conn, table = domain_db
    conn.execute(f"ALTER TABLE {table} ADD COLUMN parent_cd text")
    # Different syntax and intervening disabled parents must not truncate a subtree.
    records = [
        ("CUSTOM-root", None),
        ("CUSTOM-A", "CUSTOM-root"),
        ("CUSTOM-unrelated-syntax", "CUSTOM-A"),
        ("CUSTOM-root-looking-code", None),
        ("OTHER-cross-prefix", "CUSTOM-root"),
        ("cycle-a", "cycle-b"),
        ("cycle-b", "cycle-a"),
    ]
    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO {table} (domain_cd, domain_nm, description, parent_cd) "
            "VALUES (%s, 'Test', '', %s)",
            records,
        )
    conn.execute(f"UPDATE {table} SET is_enabled=false WHERE domain_cd='CUSTOM-A'")
    query = DOMAIN_SCOPE_SQL.replace("ardp.gov_domain", table)

    def scope(code):
        return {row[0] for row in conn.execute(query, {"domain_cd": code}).fetchall()}

    assert scope("CUSTOM-root") == {"CUSTOM-root", "CUSTOM-A", "CUSTOM-unrelated-syntax"}
    assert scope("CUSTOM-A") == {"CUSTOM-A", "CUSTOM-unrelated-syntax"}
    assert scope("unknown") == {"unknown"}
    assert scope("cycle-a") == {"cycle-a", "cycle-b"}
    assert scope("root' OR TRUE --") == {"root' OR TRUE --"}
