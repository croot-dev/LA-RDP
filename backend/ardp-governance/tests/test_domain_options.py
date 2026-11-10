"""도메인 선택지의 데이터 존재·상태·상위 계층을 검증한다."""

import sqlite3

import pytest
from ardp_governance.domain_options import domain_options


@pytest.fixture
def conn():
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript("""
        ATTACH DATABASE ':memory:' AS ardp;
        CREATE TABLE ardp.gov_domain (domain_cd text PRIMARY KEY);
        CREATE TABLE ardp.gov_term (domain_cd text, status text);
        CREATE TABLE ardp.gov_rule (domain_cd text, status text);
        INSERT INTO ardp.gov_domain VALUES
            ('IND-A'), ('IND-01'), ('IND-02'), ('IND-03'),
            ('TEC-1'), ('TEC-1001'), ('TEC-1002');
        INSERT INTO ardp.gov_term VALUES
            ('IND-01', 'ACTIVE'), ('IND-01', 'INACTIVE'), ('IND-02', 'CANDIDATE');
        INSERT INTO ardp.gov_rule VALUES
            ('TEC-1001', 'REJECTED'), ('TEC-1002', 'CANDIDATE');
    """)

    class Connection:
        def execute(self, sql, params=None):
            # EXISTS 만 쓰는 SQL 이라 드라이버의 파라미터 표기만 변환.
            return db.execute(
                sql.replace("%(terms)s", ":terms").replace("%(rules)s", ":rules"), params or {}
            )

    yield Connection()
    db.close()


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        ("terms", ["IND-01", "IND-A"]),
        ("rules", ["TEC-1", "TEC-1001"]),
        ("relations", ["IND-01", "IND-A", "TEC-1", "TEC-1001"]),
    ],
)
def test_only_populated_non_candidate_domains_and_ancestors(conn, scope, expected):
    assert domain_options(conn, scope) == expected


def test_options_follow_approval_and_deletion(conn):
    conn.execute("UPDATE ardp.gov_term SET status = 'ACTIVE' WHERE domain_cd = 'IND-02'")
    assert domain_options(conn, "terms") == ["IND-01", "IND-02", "IND-A"]
    conn.execute("DELETE FROM ardp.gov_term")
    assert domain_options(conn, "terms") == []
