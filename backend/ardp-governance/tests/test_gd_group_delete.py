"""GD 그룹 삭제 · 재생성: 다른 그룹이 생성 중이면 Lance 를 건드리지 않고 거절."""

from contextlib import contextmanager
from unittest.mock import Mock
from uuid import UUID

import pytest
from ardp_governance.api import gd_groups
from fastapi import FastAPI
from fastapi.testclient import TestClient

JOB = UUID("f93e46bb3d474ddb8a9376d4868385ad")


@pytest.fixture
def api(monkeypatch):
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"?column?": 1}  # 생성 중인 그룹 있음
    row = {"id": 7, "status": "READY", "gdb_job_id": JOB, "input_uri": "s3://ardp/x/7"}

    @contextmanager
    def use(_pool):
        yield conn

    lance = Mock()
    monkeypatch.setattr(gd_groups, "reading", use)
    monkeypatch.setattr(gd_groups, "writing", use)
    monkeypatch.setattr(gd_groups, "_row", lambda request, group_id: row)
    monkeypatch.setattr(gd_groups, "_input_exists", lambda uri: True)
    monkeypatch.setattr(gd_groups, "_delete_lance_rows", lance)
    app = FastAPI()
    app.state.pool = None
    app.include_router(gd_groups.router)
    return TestClient(app), row, lance


@pytest.mark.parametrize(
    "method,path,status", [("DELETE", "", "READY"), ("POST", "/rebuild", "FAILED")]
)
def test_refused_while_another_group_is_building(api, method, path, status):
    http, row, lance = api
    row["status"] = status
    response = http.request(method, f"/gd_groups/7{path}")
    assert response.status_code == 409
    lance.assert_not_called()
