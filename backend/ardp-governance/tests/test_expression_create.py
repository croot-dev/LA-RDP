"""표현 등록의 상태 선택과 고정 출처를 검증한다."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock

import pytest
from pydantic import ValidationError


def load_module(name: str, relative_path: str) -> ModuleType:
    """다른 컴포넌트의 src 패키지와 충돌하지 않는 이름으로 로드한다."""
    path = Path(__file__).parents[1] / "src" / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


schemas = load_module("expression_schemas", "api/terms_schemas.py")
repository = load_module("expression_repository", "repository.py")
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
