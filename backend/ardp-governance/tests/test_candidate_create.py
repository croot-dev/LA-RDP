"""후보 등록이 상태·출처·근거를 고정하는지 검증한다."""

from unittest.mock import Mock

import pytest
from ardp_governance import repository
from ardp_governance.api import candidates_schemas as schemas
from pydantic import ValidationError

RUN_ID = "0193a5c1-0000-7000-8000-000000000001"
EVIDENCE = [{"ref_type": "doc", "ref_id": "s3://ardp/doc.pdf"}]
TERM = {"domain_cd": "COMMON", "term_nm": "매출액", "description": "설명", "run_id": RUN_ID}


def test_evidence_is_required():
    """근거 없는 후보는 왜 제안됐는지 답할 수 없다."""
    with pytest.raises(ValidationError):
        schemas.CandidateTermCreate(**TERM, evidence=[])


def test_confidence_stays_within_zero_and_one():
    with pytest.raises(ValidationError):
        schemas.EvidenceIn(ref_type="doc", ref_id="s3://x", ref_confidence=1.5)


def test_term_is_inserted_as_agent_candidate():
    conn = Mock()
    repository.insert_candidate_term(
        conn, domain_cd="COMMON", term_nm="매출액", description="설명", run_id=RUN_ID
    )
    sql, params = conn.execute.call_args.args
    assert "'CANDIDATE'" in sql and "'AGENT'" in sql
    # source_ref 는 run_id 다 — AGENT 면 그 추론을 낸 run (004 §3).
    assert params == ("COMMON", "매출액", "설명", RUN_ID)


def test_expression_is_inserted_as_agent_candidate():
    conn = Mock()
    repository.insert_candidate_expression(
        conn, term_id=7, expression="sales", expression_type="SYNONYM", run_id=RUN_ID
    )
    sql, params = conn.execute.call_args.args
    assert "'CANDIDATE'" in sql and "'AGENT'" in sql
    assert params == (7, "sales", "SYNONYM", RUN_ID)


def test_evidence_points_at_exactly_one_target():
    """표의 CHECK 가 요구하는 대로 대상 하나만 채운다."""
    conn = Mock()
    repository.insert_evidence(
        conn,
        term_id=7,
        run_id=RUN_ID,
        ref_type="doc",
        ref_id="s3://ardp/doc.pdf",
        ref_reason="표 머리글에서 반복",
        ref_confidence=0.87,
    )
    params = conn.execute.call_args.args[1]
    assert params == (7, None, None, RUN_ID, "doc", "s3://ardp/doc.pdf", "표 머리글에서 반복", 0.87)


def test_request_carries_evidence_through_to_the_service_shape():
    request = schemas.CandidateTermCreate(**TERM, evidence=EVIDENCE)
    assert [item.model_dump() for item in request.evidence] == [
        {
            "ref_type": "doc",
            "ref_id": "s3://ardp/doc.pdf",
            "ref_reason": None,
            "ref_confidence": None,
        }
    ]
