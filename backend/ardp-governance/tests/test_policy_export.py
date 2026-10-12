"""봉인된 판을 JSON 문서로 조립하는 규칙을 확인한다. DB 없이 판 한 행과 사본만 준다."""

import json
from datetime import UTC, datetime

import pytest
from ardp_governance.policy_export import FORMAT, PolicyNotFound, build_document, export

_VERSION = {
    "policy_version": "gov-2026-10-12.2",
    "sealed_at": datetime(2026, 10, 12, 8, 37, 38, tzinfo=UTC),
    "sealed_by": "sslee",
    "note": "용어까지 봉인",
    "digest": "d" * 32,
    "rule_count": 1,
    "expression_count": 2,
    "term_count": 2,
}
_TERMS = [
    {"term_id": 1, "term_nm": "XCAL", "description": "제품군", "parent_term_id": None},
    {"term_id": 2, "term_nm": "XCAL-Mobile", "description": "모바일 계측", "parent_term_id": 1},
]
_RULES = [{"rule_id": 1, "rule_nm": "금액 형식", "pattern": r"^\d+\.\d{2}$"}]
_EXPRESSIONS = [
    {"expression_id": 1, "term_id": 2, "expression": "XM"},
    {"expression_id": 2, "term_id": 2, "expression": "XCAL Mobile"},
]


def _build(**changes):
    args = {
        "version": _VERSION,
        "rules": _RULES,
        "expressions": _EXPRESSIONS,
        "terms": _TERMS,
        "recomputed_digest": "d" * 32,
    } | changes
    return build_document(**args)


def test_the_document_carries_the_seal_and_every_copy() -> None:
    doc = _build()

    assert doc["format"] == FORMAT
    assert doc["policy_version"] == "gov-2026-10-12.2"
    assert doc["sealed_at"] == "2026-10-12T08:37:38+00:00"
    assert (doc["sealed_by"], doc["note"]) == ("sslee", "용어까지 봉인")
    assert doc["digest"] == {"algorithm": "md5", "value": "d" * 32, "verified": True}
    assert doc["counts"] == {"terms": 2, "rules": 1, "expressions": 2}
    assert (doc["terms"], doc["rules"], doc["expressions"]) == (_TERMS, _RULES, _EXPRESSIONS)


def test_a_term_without_expressions_is_still_in_the_document() -> None:
    """표현이 없는 용어(1번)도 판에 있다 — 용어는 표현에 붙어서만 나오지 않는다."""
    doc = _build()

    assert {t["term_id"] for t in doc["terms"]} - {e["term_id"] for e in doc["expressions"]} == {1}


def test_copies_are_exported_as_sealed() -> None:
    """사본의 키를 고르거나 바꾸지 않는다 — 봉인 때 판정이 읽던 것과 같아야 한다."""
    rule = {"rule_id": 1, "rule_type": "SHAPE", "pattern": '{"target": "claims.jsonl"}'}
    doc = _build(rules=[rule])

    assert doc["rules"] == [rule]


def test_a_changed_copy_is_not_verified() -> None:
    assert _build(recomputed_digest="e" * 32)["digest"]["verified"] is False


def test_a_missing_copy_is_not_verified_even_if_the_digest_matches() -> None:
    assert _build(expressions=_EXPRESSIONS[:1])["digest"]["verified"] is False
    assert _build(terms=_TERMS[:1])["digest"]["verified"] is False


def test_a_version_sealed_before_terms_is_still_verified() -> None:
    """`009` 이전 판은 `term_count` 가 NULL 이고 용어 사본이 없다."""
    doc = _build(version={**_VERSION, "term_count": None}, terms=[])

    assert doc["digest"]["verified"] is True
    assert doc["counts"]["terms"] == 0


def test_the_document_is_json() -> None:
    doc = _build()

    assert json.loads(json.dumps(doc, ensure_ascii=False)) == doc


def test_no_sealed_version_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    from ardp_governance import policy_repository as repo

    monkeypatch.setattr(repo, "current_version", lambda conn: None)

    with pytest.raises(PolicyNotFound):
        export(object())


def test_an_unknown_version_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    from ardp_governance import policy_repository as repo

    monkeypatch.setattr(repo, "get_version", lambda conn, name: None)

    with pytest.raises(PolicyNotFound, match="gov-1999-01-01.1"):
        export(object(), "gov-1999-01-01.1")
