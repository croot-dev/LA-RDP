"""제안 묶음 형식 — 파일만 보고 거를 수 있는 것을 확인한다."""

import pytest
from ardp_governance.proposals import FORMAT, ProposalBatch
from pydantic import ValidationError

_EVIDENCE = [{"ref_type": "block", "ref_id": "s3://ardp/job/1/x.pdf#b3", "ref_confidence": 0.8}]


def _batch(**changes):
    body = {
        "format": FORMAT,
        "batch_id": "6f1c2a9e-0000-4000-8000-000000000001",
        "proposed_by": "domain-agent 0.3.0",
        "terms": [
            {
                "key": "t1",
                "domain_cd": "DEFENSE",
                "term_nm": "작전코드",
                "description": "작전 식별 코드",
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


def test_a_batch_carries_terms_expressions_and_rules_together() -> None:
    batch = _batch()

    assert (len(batch.terms), len(batch.expressions), len(batch.rules)) == (1, 1, 1)


def test_another_format_is_refused() -> None:
    with pytest.raises(ValidationError, match="format"):
        _batch(format="ardp.governance.policy/1")


def test_every_item_needs_evidence() -> None:
    term = {"key": "t1", "domain_cd": "DEFENSE", "term_nm": "x", "description": "x", "evidence": []}

    with pytest.raises(ValidationError):
        _batch(terms=[term], expressions=[], rules=[])


def test_a_reference_names_exactly_one_of_term_id_and_key() -> None:
    expression = {
        "term": {"term_id": 1, "key": "t1"},
        "expression": "x",
        "expression_type": "SYNONYM",
        "evidence": _EVIDENCE,
    }

    with pytest.raises(ValidationError, match="정확히 하나"):
        _batch(expressions=[expression])


def test_a_key_must_be_defined_in_the_same_file() -> None:
    expression = {
        "term": {"key": "nope"},
        "expression": "x",
        "expression_type": "SYNONYM",
        "evidence": _EVIDENCE,
    }

    with pytest.raises(ValidationError, match="nope"):
        _batch(expressions=[expression])


def test_a_key_is_defined_once() -> None:
    term = _batch().model_dump()["terms"][0]

    with pytest.raises(ValidationError, match="t1"):
        _batch(terms=[term, {**term, "term_nm": "다른 이름"}])
