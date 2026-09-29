"""Real PostgreSQL checks; use a dedicated DB with governance migrations applied.

Set ARDP_GOVERNANCE_TEST_DSN explicitly. All rows are rolled back; sequences may advance.
"""

import os
from contextlib import contextmanager
from uuid import uuid4

import psycopg
import pytest
from ardp_governance.errors import DeletionConflict, InvalidStatus
from ardp_governance.rules_service import RuleService
from psycopg.rows import dict_row


@pytest.fixture
def database():
    dsn = os.environ.get("ARDP_GOVERNANCE_TEST_DSN")
    if not dsn:
        pytest.skip("ARDP_GOVERNANCE_TEST_DSN is not configured")
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        with conn.transaction(force_rollback=True):
            yield conn


def service(conn):
    class Pool:
        @contextmanager
        def connection(self):
            yield conn

    return RuleService(Pool())


def seed(conn):
    name = str(uuid4())
    domain = conn.execute("SELECT domain_cd FROM ardp.gov_domain LIMIT 1").fetchone()["domain_cd"]
    term = conn.execute(
        "INSERT INTO ardp.gov_term (domain_cd, term_nm, description, origin) "
        "VALUES (%s, %s, 'test', 'LEGACY') RETURNING term_id",
        (domain, name),
    ).fetchone()["term_id"]
    rule = conn.execute(
        "INSERT INTO ardp.gov_rule "
        "(domain_cd, rule_nm, description, term_id, rule_policy, rule_type, status, origin) "
        "VALUES (%s, %s, 'test', %s, 'QUALITY', 'REQUIRED', 'CANDIDATE', 'AGENT') "
        "RETURNING rule_id",
        (domain, name, term),
    ).fetchone()["rule_id"]
    conn.execute(
        "INSERT INTO ardp.gov_evidence (rule_id, ref_type, ref_id) VALUES (%s, 'doc', %s)",
        (rule, name),
    )
    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
    return rule


def test_review_audit_and_cascade(database):
    conn = database
    rule = seed(conn)
    subject = service(conn)
    result = subject.change_status(rule, "ACTIVE", None)
    assert result["reviewed_by"] == result["updated_by"] == "ardp"
    assert result["reviewed_at"] is not None
    with pytest.raises(DeletionConflict):
        subject.delete_rule(rule)
    subject.change_status(rule, "INACTIVE", "test deactivation")
    subject.delete_rule(rule)
    assert (
        conn.execute("SELECT 1 FROM ardp.gov_evidence WHERE rule_id = %s", (rule,)).fetchone()
        is None
    )
    logs = conn.execute(
        "SELECT action, changed_by FROM ardp.gov_change_log "
        "WHERE table_nm = 'gov_rule' AND row_pk = %s ORDER BY change_id",
        (str(rule),),
    ).fetchall()
    assert [row["action"] for row in logs] == ["INSERT", "UPDATE", "UPDATE", "DELETE"]
    assert all(row["changed_by"] == "ardp" for row in logs[1:])


def test_agent_without_evidence_rolls_back_status(database):
    conn = database
    rule = seed(conn)
    conn.execute("DELETE FROM ardp.gov_evidence WHERE rule_id = %s", (rule,))
    with pytest.raises(InvalidStatus, match="AGENT"):
        service(conn).change_status(rule, "ACTIVE", None)
    assert service(conn).get_rule(rule)["status"] == "CANDIDATE"
    count = conn.execute(
        "SELECT count(*) AS n FROM ardp.gov_change_log "
        "WHERE table_nm = 'gov_rule' AND row_pk = %s AND action = 'UPDATE'",
        (str(rule),),
    ).fetchone()["n"]
    assert count == 0
