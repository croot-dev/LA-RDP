"""테스트 공용 패키지 별칭과 롤백 전용 도메인 DB 픽스처.

규칙 9 로 소스 루트는 전원 `src` 라 그 이름으로 import 불가 (test_06 이 집행).
배포 이름에서 딴 별칭 `ardp_governance` 로 패키지를 등록해 두고 테스트는 그 이름으로 import.
"""

from __future__ import annotations

import os
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

_SRC = Path(__file__).resolve().parent.parent / "src"
ALIAS = "ardp_governance"

if ALIAS not in sys.modules:
    _spec = spec_from_file_location(
        ALIAS, _SRC / "__init__.py", submodule_search_locations=[str(_SRC)]
    )
    assert _spec and _spec.loader, f"패키지를 열 수 없다: {_SRC}"
    _package = module_from_spec(_spec)
    sys.modules[ALIAS] = _package
    _spec.loader.exec_module(_package)


@pytest.fixture
def domain_db():
    """도메인 DB 검사는 별도 스키마에서 실행하고 DDL·데이터 모두 롤백한다."""
    dsn = os.environ.get("ARDP_GOVERNANCE_TEST_DSN")
    if not dsn:
        pytest.skip("ARDP_GOVERNANCE_TEST_DSN is not configured")
    with psycopg.connect(dsn) as conn, conn.transaction(force_rollback=True):
        namespace = "domain_test_" + uuid4().hex
        conn.execute(f"CREATE SCHEMA {namespace}")
        table = f"{namespace}.gov_domain"
        conn.execute(
            f"CREATE TABLE {table} (domain_cd text PRIMARY KEY, domain_nm text NOT NULL, "
            "description text NOT NULL, is_enabled boolean NOT NULL DEFAULT true)"
        )
        yield conn, table
