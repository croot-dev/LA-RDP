"""`POST /main/execute`. 접수의 응답 코드가 오케스트레이터의 판단을 정하므로 코드마다 본다.

202 는 받았다, 4xx 는 다시 보내도 같다(영구 실패), 503 은 지금은 못 받는다(다음 주기)다.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from uuid import uuid4

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings

_FILER = "http://filer.test/buckets"


@pytest.fixture()
def ready_settings(settings: Settings) -> Settings:
    """스토리지가 설정된 상태다. 워커는 실제로 붙지 않는다. 접수만 본다."""
    return settings.model_copy(
        update={
            "s3_endpoint": "http://127.0.0.1:5000",
            "s3_access_key": "k",
            "s3_secret_key": "v",
            "s3_filer_url": _FILER,
        }
    )


@pytest.fixture()
def client(ready_settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다."""
    app = create_app(ready_settings)
    with TestClient(app) as started:
        yield started


async def _job_connection(pool: asyncpg.Pool) -> int:
    async with pool.acquire() as conn:
        found: int = await conn.fetchval(
            "INSERT INTO ardp.job_connection "
            "(job_id, role, connection_nm, connection_type, config, secret) "
            "VALUES (1, 'source', 'ftp-dev', 'ftp', $1::jsonb, 'pw') RETURNING job_connection_id",
            json.dumps({"host": "h", "port": 21, "base_path": "/", "username": "u"}),
        )
    return found


def _body(run_id: str, job_connection_id: int) -> dict:
    return {
        "input_uri": "/upload/a.pdf",
        "output_uri": f"{_FILER}/ardp/job/42/3/{run_id}/",
        "callback_url": f"http://orchestrator.test/callback/{run_id}?t=token",
        "parameters": {"domain_code": "DOM-001", "job_connection_id": job_connection_id},
    }


async def _row(pool: asyncpg.Pool, run_id: str) -> dict:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT * FROM ardp.collect_runs WHERE run_id = $1::uuid", run_id)
    assert row is not None
    return dict(row)


# ── 202 ─────────────────────────────────────────────────────────────
async def test_a_request_is_accepted_and_queued(client: TestClient, pool: asyncpg.Pool):
    """계약 그대로 202 `{accepted, component_version}` 이고, run 이 큐에 들어간다."""
    jc = await _job_connection(pool)
    run_id = str(uuid4())

    response = client.post("/main/execute", json=_body(run_id, jc))

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["accepted"] is True
    assert body["component_version"]

    row = await _row(pool, run_id)
    assert row["status"] == "queued"
    assert row["job_connection_id"] == jc
    assert row["source_path"] == "/upload/a.pdf"
    # HTTP 프리픽스를 s3:// 로 접어 둔다. 워커가 쓰는 것은 이것이다.
    assert row["output_prefix"] == f"s3://ardp/job/42/3/{run_id}/"


async def test_the_same_run_twice_is_still_one_row(client: TestClient, pool: asyncpg.Pool):
    """같은 run 을 다시 보내도 202 이고 행은 하나다. 멱등키는 run_id 다."""
    jc = await _job_connection(pool)
    run_id = str(uuid4())

    first = client.post("/main/execute", json=_body(run_id, jc))
    second = client.post("/main/execute", json=_body(run_id, jc))

    assert (first.status_code, second.status_code) == (202, 202)
    async with pool.acquire() as conn:
        assert await conn.fetchval("SELECT count(*) FROM ardp.collect_runs") == 1


async def test_extra_parameters_pass_through(client: TestClient, pool: asyncpg.Pool):
    """`parameters` 의 다른 키는 오케스트레이터 어휘다. 거절하지 않는다."""
    jc = await _job_connection(pool)
    body = _body(str(uuid4()), jc)
    body["parameters"]["overwrite"] = False

    assert client.post("/main/execute", json=body).status_code == 202


# ── 4xx: 다시 보내도 같다 ───────────────────────────────────────────
async def test_an_unknown_job_connection_is_400(client: TestClient):
    """조회는 됐는데 행이 없다. Job 이 지워졌거나 번호가 틀린 것이라 다시 보내도 같다."""
    response = client.post("/main/execute", json=_body(str(uuid4()), 99999))

    assert response.status_code == 400
    assert response.json()["code"] == "unknown_job_connection"


async def test_a_missing_job_connection_id_is_422(client: TestClient, pool: asyncpg.Pool):
    """`parameters.job_connection_id` 는 필수다. 없으면 어느 원천인지 모른다."""
    body = _body(str(uuid4()), await _job_connection(pool))
    del body["parameters"]["job_connection_id"]

    response = client.post("/main/execute", json=body)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


async def test_a_callback_url_without_a_run_id_is_422(client: TestClient, pool: asyncpg.Pool):
    body = _body(str(uuid4()), await _job_connection(pool))
    body["callback_url"] = "http://orchestrator.test/callback/not-a-uuid?t=token"

    response = client.post("/main/execute", json=body)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_execute_request"


async def test_an_output_uri_that_is_not_a_prefix_is_422(client: TestClient, pool: asyncpg.Pool):
    """슬래시로 끝나지 않으면 파일 이름을 그쪽이 정한 것이다. 계약과 다르다."""
    run_id = str(uuid4())
    body = _body(run_id, await _job_connection(pool))
    body["output_uri"] = f"{_FILER}/ardp/job/42/3/{run_id}/a.pdf"

    response = client.post("/main/execute", json=body)

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_execute_request"


async def test_an_output_uri_outside_the_filer_is_422(client: TestClient, pool: asyncpg.Pool):
    """우리가 아는 스토리지 뿌리 밖이면 어디에 쓰라는 것인지 모른다."""
    body = _body(str(uuid4()), await _job_connection(pool))
    body["output_uri"] = "http://elsewhere.test/buckets/ardp/job/42/3/x/"

    response = client.post("/main/execute", json=body)

    assert response.status_code == 422


# ── 503: 지금은 못 받는다 ──────────────────────────────────────────
async def test_a_broken_lookup_is_503_not_400(client: TestClient, pool: asyncpg.Pool):
    """사본 표를 못 읽으면 503 이다. 400 이면 오케스트레이터가 그 배치를 영구 실패로 닫는다.

    오케스트레이터 migrate 가 안 돈 상황을 표를 지워서 만든다.
    """
    body = _body(str(uuid4()), 1)
    async with pool.acquire() as conn:
        await conn.execute("DROP TABLE ardp.job_connection")

    response = client.post("/main/execute", json=body)

    assert response.status_code == 503
    assert response.json()["code"] == "job_connection_unavailable"


def test_without_storage_the_route_is_503(settings: Settings, pool: asyncpg.Pool):
    """스토리지 설정이 없으면 접수하지 않는다. 받아 두면 전부 실패로 기록된다."""
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.post("/main/execute", json=_body(str(uuid4()), 1))

    assert response.status_code == 503
    assert response.json()["code"] == "storage_not_configured"


def test_the_old_collections_route_is_gone(client: TestClient):
    """폴링 API 는 부르는 곳이 없다. 남겨 두면 두 입구가 된다."""
    assert client.post("/collections", json={}).status_code == 404
