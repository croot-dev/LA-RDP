"""테스트가 «실제로 조립된 컨텍스트»를 본다.

가짜 컨텍스트를 만들면 조립 규약(조건·2단계 연결)이 검증되지 않는다.
격리는 임시 디렉토리로 한다 — 저장소 경로만 옮기면 실제 부팅 경로 그대로다.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def ctx(tmp_path_factory):
    from ardp.autoconfigure import bootstrap

    workspace = tmp_path_factory.mktemp("ardp")
    previous = dict(os.environ)
    os.environ.update(
        {
            "ARDP_PROFILE": "local",
            "ARDP_CONFIG_DIR": str(REPO / "config"),
            "ARDP_PRODUCT_DIR": str(REPO / "product"),
            "ARDP_CUSTOMER_DIR": str(REPO / "customer"),
            "ARDP_STORES__OBJECT__ROOT": str(workspace / "objects"),
            "ARDP_STORES__RELATIONAL__PATH": str(workspace / "ardp.sqlite3"),
            "ARDP_STORES__VECTOR__PATH": str(workspace / "vector.sqlite3"),
            "ARDP_STORES__GRAPH__PATH": str(workspace / "graph.sqlite3"),
            "ARDP_COMPONENTS__CONNECTOR__ROOT": str(REPO / "seed"),
        }
    )
    try:
        yield bootstrap()
    finally:
        os.environ.clear()
        os.environ.update(previous)
