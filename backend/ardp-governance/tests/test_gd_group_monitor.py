"""GD 상태 확인: GDB 에 hex job_id 를 보내고 응답을 상태로 반영."""

import asyncio
from contextlib import contextmanager
from uuid import UUID

import pytest
from ardp_governance.api import gd_groups

JOB = UUID("f93e46bb3d474ddb8a9376d4868385ad")


class FakeConn:
    def __init__(self, rows):
        self.rows = rows
        self.updates = []

    def execute(self, sql, params=()):
        if sql.lstrip().startswith("UPDATE") and "gdb_job_id = %s" in sql:
            self.updates.append(params)
        rows = self.rows if sql.lstrip().startswith("SELECT") else []
        return type("Result", (), {"fetchall": lambda _: rows})()


@pytest.fixture
def conn(monkeypatch, request):
    current = getattr(request, "param", "CREATING")
    fake = FakeConn([{"id": 1, "gdb_job_id": JOB, "status": current}])

    @contextmanager
    def use(_pool):
        yield fake

    monkeypatch.setattr(gd_groups, "reading", use)
    monkeypatch.setattr(gd_groups, "writing", use)
    return fake


@pytest.mark.parametrize(
    "body,status",
    [
        (
            {"code": "success", "data": {"status": "completed", "report_uri": "s3://a/r.json"}},
            "READY",
        ),
        ({"code": "success", "data": {"status": "running"}}, "CREATING"),
        ({"code": "success", "data": {"status": "cancelling"}}, "CANCELLING"),
        ({"code": "job_not_found", "data": None}, "FAILED"),
    ],
)
def test_poll_maps_gdb_status(monkeypatch, conn, body, status):
    sent = []

    async def gdb(method, path, **kwargs):
        sent.append(kwargs["params"]["job_id"])
        return body

    monkeypatch.setattr(gd_groups, "_gdb", gdb)
    asyncio.run(gd_groups.poll_once(None, 10))
    assert sent == [JOB.hex]
    assert conn.updates[0][1] == status


@pytest.mark.parametrize("conn", ["CANCELLING"], indirect=True)
def test_cancelling_does_not_fall_back_while_gdb_still_runs(monkeypatch, conn):
    async def gdb(method, path, **kwargs):
        return {"code": "success", "data": {"status": "running"}}

    monkeypatch.setattr(gd_groups, "_gdb", gdb)
    asyncio.run(gd_groups.poll_once(None, 10))
    assert conn.updates[0][1] == "CANCELLING"


def test_poll_keeps_creating_on_lookup_error(monkeypatch, conn):
    async def gdb(method, path, **kwargs):
        return {"code": "internal_error", "message": "boom"}

    monkeypatch.setattr(gd_groups, "_gdb", gdb)
    asyncio.run(gd_groups.poll_once(None, 10))
    assert conn.updates == []
