"""표현 등록의 상태 선택과 고정 출처를 검증한다."""

from unittest.mock import Mock

import pytest
from ardp_governance import repository
from ardp_governance.api import terms_schemas as schemas
from pydantic import ValidationError

PAYLOAD = {"expression": "sales", "expression_type": "SYNONYM"}


def test_default_status():
    assert schemas.ExpressionCreate(**PAYLOAD).status == "ACTIVE"


def test_repository_default_status():
    conn = Mock()
    repository.insert_expression(conn, term_id=7, **PAYLOAD)
    assert conn.execute.call_args.args[1] == (7, "sales", "SYNONYM", "ACTIVE")


@pytest.mark.parametrize("status", ["ACTIVE", "INACTIVE", "REJECTED"])
def test_selected_status_is_inserted_with_legacy_origin(status):
    request = schemas.ExpressionCreate(**PAYLOAD, status=status)
    conn = Mock()
    repository.insert_expression(conn, term_id=7, **request.model_dump())
    sql, params = conn.execute.call_args.args
    assert params == (7, "sales", "SYNONYM", status)
    assert "'LEGACY'" in sql


@pytest.mark.parametrize("status", ["CANDIDATE", "UNKNOWN"])
def test_unassignable_status_is_rejected(status):
    with pytest.raises(ValidationError):
        schemas.ExpressionCreate(**PAYLOAD, status=status)
