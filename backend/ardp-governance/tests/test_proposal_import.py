"""제안 묶음의 일괄 등록 — 생성 · 건너뜀 · 거부와 전부-아니면-전무를 확인한다.

DB 대신 저장소 함수를 메모리 표로 바꿔 끼운다. 지연 트리거처럼 DB 만 아는 동작은
`ARDP_GOVERNANCE_TEST_DSN` 이 있는 환경에서 따로 본다.
"""

from contextlib import contextmanager

import pytest
from ardp_governance import policy_repository, proposal_import, repository, rules_repository
from ardp_governance.proposals import FORMAT, ProposalBatch

_BATCH_ID = "6f1c2a9e-0000-4000-8000-000000000001"
_EVIDENCE = [{"ref_type": "block", "ref_id": "s3://ardp/job/1/x.pdf#b3", "ref_confidence": 0.8}]


class FakeConn:
    def __init__(self) -> None:
        self.committed = self.rolled_back = False

    @contextmanager
    def transaction(self):
        yield

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> dict:
    state = {
        "codes": {
            ("gov_domain", "domain_cd"): {"DEFENSE", "COMMON"},
            ("gov_expression_type", "expression_type"): {"SYNONYM", "FIELD_NAME"},
            ("gov_ref_type", "ref_type"): {"block", "doc"},
            ("gov_rule_policy", "rule_policy"): {"STANDARD"},
            ("gov_rule_type", "rule_type"): {"FORMAT", "REQUIRED"},
        },
        "terms": {("DEFENSE", "부대코드"): 108},
        "expressions": {},
        "rules": {},
        "evidence": [],
        "parents": {},
        "versions": {"gov-2026-10-12.2"},
        "next": 1000,
    }

    def new_id() -> int:
        state["next"] += 1
        return state["next"]

    def insert_term(conn, *, domain_cd, term_nm, description, run_id):
        state["terms"][(domain_cd, term_nm)] = term_id = new_id()
        return {"term_id": term_id}

    def insert_expression(conn, *, term_id, expression, expression_type, run_id):
        state["expressions"][(term_id, expression)] = expression_id = new_id()
        return {"expression_id": expression_id}

    def insert_rule(conn, *, domain_cd, rule_nm, run_id, **_):
        state["rules"][(domain_cd, rule_nm)] = rule_id = new_id()
        return {"rule_id": rule_id}

    p = monkeypatch.setattr
    p(repository, "set_actor", lambda conn, actor: None)
    p(repository, "check_deferred_constraints", lambda conn: None)
    p(repository, "code_exists", lambda conn, t, c, v: v in state["codes"][(t, c)])
    p(repository, "find_term_by_name", lambda conn, d, n: state["terms"].get((d, n)))
    p(
        repository,
        "get_term",
        lambda conn, i: {"term_id": i} if i in state["terms"].values() else None,
    )
    p(repository, "find_expression", lambda conn, t, e: state["expressions"].get((t, e)))
    p(repository, "insert_candidate_term", insert_term)
    p(repository, "insert_candidate_expression", insert_expression)
    p(repository, "insert_evidence", lambda conn, **row: state["evidence"].append(row))
    p(
        repository,
        "set_term_parent",
        lambda conn, c, parent: state["parents"].__setitem__(c, parent),
    )
    p(rules_repository, "find_rule_by_name", lambda conn, d, n: state["rules"].get((d, n)))
    p(rules_repository, "insert_candidate_rule", insert_rule)
    p(policy_repository, "get_version", lambda conn, v: {} if v in state["versions"] else None)
    return state


def _batch(**changes) -> ProposalBatch:
    body = {
        "format": FORMAT,
        "batch_id": _BATCH_ID,
        "base_policy_version": "gov-2026-10-12.2",
        "proposed_by": "domain-agent 0.3.0",
        "terms": [
            {
                "key": "t1",
                "domain_cd": "DEFENSE",
                "term_nm": "작전코드",
                "description": "작전 식별 코드",
                "parent": {"term_id": 108},
                "evidence": _EVIDENCE,
            },
        ],
        "expressions": [
            {
                "term": {"key": "t1"},
                "expression": "OP_CD",
                "expression_type": "FIELD_NAME",
                "evidence": _EVIDENCE,
            },
            {
                "term": {"term_id": 108},
                "expression": "부대 식별번호",
                "expression_type": "SYNONYM",
                "evidence": _EVIDENCE,
            },
        ],
        "rules": [
            {
                "term": {"key": "t1"},
                "domain_cd": "DEFENSE",
                "rule_nm": "작전코드 형식",
                "rule_policy": "STANDARD",
                "rule_type": "FORMAT",
                "pattern": "^OP-\\d{4}$",
                "description": "OP- 뒤 숫자 4자리",
                "evidence": _EVIDENCE,
            },
        ],
    } | changes
    return ProposalBatch.model_validate(body)


def _apply(batch: ProposalBatch, *, dry_run: bool = False) -> tuple[FakeConn, object]:
    conn = FakeConn()
    return conn, proposal_import.apply(conn, batch, actor="agent:test", dry_run=dry_run)


def test_a_new_term_and_what_points_at_it_are_created_together(db: dict) -> None:
    conn, report = _apply(_batch())

    assert report.counts() == {
        "term": {"created": 1, "skipped": 0, "rejected": 0},
        "parent": {"created": 1, "skipped": 0, "rejected": 0},
        "expression": {"created": 2, "skipped": 0, "rejected": 0},
        "rule": {"created": 1, "skipped": 0, "rejected": 0},
    }
    assert report.applied and conn.committed and not conn.rolled_back
    term_id = db["terms"][("DEFENSE", "작전코드")]
    assert db["expressions"][(term_id, "OP_CD")]
    assert db["parents"] == {term_id: 108}


def test_every_created_item_gets_its_evidence_under_the_batch_id(db: dict) -> None:
    _apply(_batch())

    targets = [
        next(k for k in ("term_id", "expression_id", "rule_id") if k in row)
        for row in db["evidence"]
    ]
    assert sorted(targets) == ["expression_id", "expression_id", "rule_id", "term_id"]
    assert {row["run_id"] for row in db["evidence"]} == {_BATCH_ID}


def test_the_same_batch_twice_only_skips(db: dict) -> None:
    _apply(_batch())
    conn, report = _apply(_batch())

    assert all(n["created"] == 0 and n["rejected"] == 0 for n in report.counts().values())
    assert report.applied


def test_an_existing_term_is_skipped_and_its_key_still_resolves(db: dict) -> None:
    db["terms"][("DEFENSE", "작전코드")] = 77

    _, report = _apply(_batch())

    term = next(o for o in report.outcomes if o.kind == "term")
    assert (term.result, term.id) == ("skipped", 77)
    assert (77, "OP_CD") in db["expressions"]
    assert "parent" not in report.counts()  # 기존 용어의 상위는 건드리지 않는다


def test_one_rejection_rolls_back_everything_and_lists_every_reason(db: dict) -> None:
    batch = _batch()
    batch.expressions[1].expression_type = "NOPE"
    batch.rules[0].rule_policy = "NOPE"

    conn, report = _apply(batch)

    assert not report.applied and conn.rolled_back and not conn.committed
    assert [(o.kind, o.reason) for o in report.rejected] == [
        ("expression", "없는 표현 유형: NOPE"),
        ("rule", "없는 코드: rule_policy=NOPE"),
    ]


def test_items_pointing_at_a_rejected_term_are_rejected_too(db: dict) -> None:
    batch = _batch()
    batch.terms[0].domain_cd = "NOPE"

    _, report = _apply(batch)

    reasons = {o.kind: o.reason for o in report.rejected}
    assert reasons["term"] == "없는 도메인: NOPE"
    assert "t1" in reasons["rule"]


def test_a_format_rule_without_a_pattern_is_rejected(db: dict) -> None:
    batch = _batch()
    batch.rules[0].pattern = None

    _, report = _apply(batch)

    assert [o.reason for o in report.rejected] == ["FORMAT 규칙에는 pattern 이 필요"]


def test_dry_run_reports_but_does_not_commit(db: dict) -> None:
    conn, report = _apply(_batch(), dry_run=True)

    assert not report.rejected
    assert not report.applied and conn.rolled_back and not conn.committed


def test_an_unknown_base_version_is_a_warning_not_a_rejection(db: dict) -> None:
    _, report = _apply(_batch(base_policy_version="gov-1999-01-01.1"))

    assert report.warnings and "gov-1999-01-01.1" in report.warnings[0]
    assert report.applied
