"""수집 API.

**엔진은 여기서 안 본다.** 전송·재시도·회수는 `test_collect_runner.py` 가
실제 원천과 moto 로 본다. 여기서 러너까지 돌리면 접수한 항목이 시험 도중에
`queued` 를 벗어나고, 그러면 취소와 조회의 단언이 무엇을 확인했는지가 아니라
언제 확인했는지에 달리게 된다. 그래서 대부분의 픽스처는 러너의 루프를 띄우지 않는다.

**루프를 띄우는 것 자체는 따로 확인한다.** `test_the_lifespan_runs_the_collect_runner`
가 그 자리다. 그것이 없으면 배선을 지워도 아무 검사가 실패하지 않는 상태가
된다. 이 저장소에서 그런 초록이 여섯 번 나왔다.
"""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings
from connector.services.collections import CollectRunner
from tests.integration.conftest import FtpFixture

#: moto 를 띄우지 않는다. 이 파일은 실제로 올리는 자리까지 가지 않는다. 값이 있기만 하면
#: 수집 라우트가 503 을 안 낸다는 것이 여기서 쓰는 성질의 전부다.
_S3_ENDPOINT = "http://127.0.0.1:5000"

#: 상한을 작게 잡는다. 1000개짜리 본문을 만들어 상한을 확인하는 것은 느리기만 하고,
#: 라우트가 설정 대신 숫자를 박아 두었으면 오히려 이 작은 값에서만 드러난다.
_MAX_ITEMS = 5
_MAX_TICKETS = 4


def _settings(postgres_dsn: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "pg_dsn": postgres_dsn,
        "s3_endpoint": _S3_ENDPOINT,
        "s3_access_key": "k",
        "s3_secret_key": "v",  # noqa: S106 (moto 도 띄우지 않으므로 검증되는 값이 아니다)
        "collect_max_items_per_request": _MAX_ITEMS,
        "collect_max_tickets_per_query": _MAX_TICKETS,
        "collect_report_batch_size": _MAX_TICKETS,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]  # 키는 위에서 다 채운다


@pytest.fixture()
def idle_runner(monkeypatch: pytest.MonkeyPatch) -> None:
    """디스패처·보고 루프를 안 띄운다. 이 파일이 보는 것은 문이지 엔진이 아니다."""

    async def _no_loops(self: CollectRunner) -> None:
        return None

    monkeypatch.setattr(CollectRunner, "start", _no_loops)


# **`ftp_server` 를 앱보다 먼저 세운다.** 픽스처 정리는 세운 역순이라, 이렇게
# 두어야 앱이 내려간 뒤에 원천이 닫힌다. 순서가 반대면 진행 중이던 스캔 밑에서
# 원천이 사라지고, 그때 ftplib 소켓이 닫히지 않은 채 남는다.
# 그 경고는 한참 뒤 다른 테스트의 정리 시점에 GC 가 터뜨린다.
@pytest.fixture()
def client(
    ftp_server: FtpFixture, postgres_dsn: str, pool: asyncpg.Pool, idle_runner: None
) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    with TestClient(create_app(_settings(postgres_dsn))) as started:
        yield started


@pytest.fixture()
def client_without_storage(
    ftp_server: FtpFixture, postgres_dsn: str, pool: asyncpg.Pool, idle_runner: None
) -> Iterator[TestClient]:
    """스토리지 설정만 비운 앱. 나머지는 같다."""
    settings = _settings(postgres_dsn, s3_endpoint="", s3_access_key="", s3_secret_key="")
    with TestClient(create_app(settings)) as started:
        yield started


def _register(client: TestClient, ftp_server: FtpFixture, *, name: str = "고객상담 NAS") -> str:
    """커넥션을 등록하고 `job_connection_ref` 를 돌려준다.

    이번 마일스톤에서 그 값은 커넥터의 `connection_id` 로 해석된다
    (설계문서 0002 13장).
    """
    created = client.post(
        "/connections",
        json={
            "name": name,
            "connection_type": "ftp",
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": "/",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    assert created.status_code == 201, created.text
    return str(created.json()["connection_id"])


@pytest.fixture()
def connection_ref(client: TestClient, ftp_server: FtpFixture) -> str:
    return _register(client, ftp_server)


def _items(count: int, *, prefix: str = "f") -> list[dict[str, str]]:
    return [
        {
            "file_ref": f"{prefix}-{index}",
            "source_path": f"/{prefix}-{index}.csv",
            "output_uri": f"s3://ardp/jobs/8/{prefix}-{index}.csv",
        }
        for index in range(count)
    ]


def _accept(client: TestClient, ref: str, items: list[dict[str, str]], **extra: object) -> dict:
    body = {"job_connection_ref": ref, "source_path": "/data", "items": items}
    body.update(extra)
    return client.post("/collections", json=body).json()


async def _statuses(pool: asyncpg.Pool, collection_id: int) -> dict[str, str]:
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT file_ref, status FROM ardp.collection_items WHERE collection_id = $1",
            collection_id,
        )
    return {row["file_ref"]: row["status"] for row in rows}


async def _count_rows(pool: asyncpg.Pool, table: str) -> int:
    async with pool.acquire() as conn:
        return int(await conn.fetchval(f"SELECT count(*) FROM ardp.{table}"))  # noqa: S608


# ── 접수 ────────────────────────────────────────────────────────────
async def test_accepting_a_request_returns_the_collection_id(
    client: TestClient, connection_ref: str, pool: asyncpg.Pool
):
    """접수 응답에 티켓 목록을 싣지 않습니다.

    티켓은 콜백과 조회 응답에 file_ref 와 나란히 실려 갑니다. 응답에 전부
    실으면 끊겼을 때 부르는 쪽이 티켓을 모르는 상태가 됩니다.
    """
    response = client.post(
        "/collections",
        json={
            "job_connection_ref": connection_ref,
            "source_path": "/data",
            "callback_url": "http://orchestrator.invalid/collections/callback",
            "items": _items(3),
        },
    )

    assert response.status_code == 201, response.text
    body = response.json()
    # **필드가 이 셋뿐이다.** 티켓이 없다는 것을 부재로만 확인하면 이름을 바꿔 실어도
    # 통과한다. 그래서 무엇이 있는지를 통째로 확인한다.
    assert set(body) == {"collection_id", "accepted_count", "duplicate_count"}
    assert (body["accepted_count"], body["duplicate_count"]) == (3, 0)

    # 3개가 실제로 들어갔다. 확인하지 않으면 accepted_count 가 len(items) 를 그대로
    # 돌려주기만 해도 위 단언이 통과한다.
    assert len(await _statuses(pool, body["collection_id"])) == 3

    # 그리고 호출하는 쪽은 자기 file_ref 로 티켓을 되짚을 수 있다. 응답에 싣지
    # 않은 것이 사라진 것은 아니라는 사실을 함께 확인한다.
    found = client.post("/collections/status", json={"file_refs": ["f-0", "f-1", "f-2"]})
    assert found.status_code == 200, found.text
    assert sorted(report["file_ref"] for report in found.json()["reports"]) == [
        "f-0",
        "f-1",
        "f-2",
    ]
    assert all(report["ticket_id"] > 0 for report in found.json()["reports"])


async def test_too_many_items_is_rejected(
    client: TestClient, connection_ref: str, pool: asyncpg.Pool
):
    """상한을 넘기면 400 입니다. 조용히 자르지 않습니다."""
    response = client.post(
        "/collections",
        json={
            "job_connection_ref": connection_ref,
            "source_path": "/data",
            "items": _items(_MAX_ITEMS + 1),
        },
    )

    assert response.status_code == 400, response.text
    body = response.json()
    assert body["code"] == "invalid_collect_request"
    # 몇 개까지인지 응답에 적는다 (설계문서 0002 8장). 부르는 쪽은 이 숫자로
    # 몇 번에 나눠 보낼지 정한다.
    assert str(_MAX_ITEMS) in body["detail"]
    assert str(_MAX_ITEMS + 1) in body["detail"]

    # **조용히 자르지 않는다.** 상한만큼만 받아 두고 나머지를 버리면 호출하는
    # 쪽은 여섯 개를 보내고 다섯 개가 처리된 것을 모른다.
    assert await _count_rows(pool, "collections") == 0
    assert await _count_rows(pool, "collection_items") == 0


async def test_an_empty_item_list_is_rejected(
    client: TestClient, connection_ref: str, pool: asyncpg.Pool
):
    """0 개를 수집하는 것은 대부분 실수입니다."""
    response = client.post(
        "/collections",
        json={"job_connection_ref": connection_ref, "source_path": "/data", "items": []},
    )

    assert response.status_code == 400, response.text
    # 422(invalid_request)로 나가면 본문 형식이 틀린 것으로 읽힌다. 형식은 맞고
    # 값이 비어 있는 것이다.
    assert response.json()["code"] == "invalid_collect_request"
    assert await _count_rows(pool, "collections") == 0


async def test_an_unknown_connection_is_rejected(client: TestClient, pool: asyncpg.Pool):
    """없는 커넥션으로 접수하면 400 입니다."""
    for ref in ("999999999", "jc-8-1"):
        response = client.post(
            "/collections",
            json={"job_connection_ref": ref, "source_path": "/data", "items": _items(1)},
        )

        assert response.status_code == 400, response.text
        assert response.json()["code"] == "unknown_connection_ref"
        assert ref in response.json()["detail"]

    # 티켓을 만들어 두면 워커가 매 주기 그 커넥션을 찾다가 실패한다.
    assert await _count_rows(pool, "collections") == 0
    assert await _count_rows(pool, "collection_items") == 0


async def test_an_output_uri_that_is_not_s3_is_rejected(
    client: TestClient, connection_ref: str, pool: asyncpg.Pool
):
    """형식이 틀린 output_uri 는 접수에서 걸립니다.

    전송 시점에 걸리면 그때는 이미 티켓이 발행된 뒤라, 오타 하나가
    storage_failed 라는 전송 실패로 보고됩니다. 부르는 쪽은 스토리지가 고장 난
    줄로 읽습니다. 형식의 정본은 storage.parse_s3_uri 하나입니다.
    """
    for broken in ("/jobs/8/a.csv", "s3://ardp", "s3://ardp/", "s3:///a.csv"):
        items = _items(2)
        items[1]["output_uri"] = broken

        response = client.post(
            "/collections",
            json={"job_connection_ref": connection_ref, "source_path": "/data", "items": items},
        )

        assert response.status_code == 400, f"{broken}: {response.text}"
        body = response.json()
        assert body["code"] == "invalid_collect_request"
        # 어느 항목인지 말한다. 1000 개 중 하나가 틀렸을 때 그 말이 없으면
        # 부르는 쪽은 본문을 처음부터 훑어야 한다.
        assert "f-1" in body["detail"]

    # 멀쩡한 첫 항목까지 통째로 거절한다. 부분 접수는 몇 개가 들어갔는지를
    # 부르는 쪽이 다시 물어야 알게 만든다.
    assert await _count_rows(pool, "collection_items") == 0


async def test_resubmitting_the_same_request_reports_duplicates(
    client: TestClient, connection_ref: str, pool: asyncpg.Pool
):
    """두 번 보내도 티켓이 두 벌 생기지 않습니다."""
    first = _accept(client, connection_ref, _items(3))
    assert (first["accepted_count"], first["duplicate_count"]) == (3, 0)

    again = _accept(client, connection_ref, _items(3), collection_id=first["collection_id"])

    assert again["collection_id"] == first["collection_id"]
    assert (again["accepted_count"], again["duplicate_count"]) == (0, 3)

    # 세 개 그대로다. duplicate_count 만 맞고 행이 여섯이면 그 응답은 거짓이다.
    assert await _count_rows(pool, "collection_items") == 3

    # 섞여 와도 새 항목만 들어간다.
    mixed = _accept(
        client,
        connection_ref,
        _items(2) + _items(2, prefix="g"),
        collection_id=first["collection_id"],
    )
    assert (mixed["accepted_count"], mixed["duplicate_count"]) == (2, 2)
    assert await _count_rows(pool, "collection_items") == 5


async def test_appending_to_a_collection_rejects_a_changed_request(
    client: TestClient, connection_ref: str, ftp_server: FtpFixture, pool: asyncpg.Pool
):
    """이어 붙일 때 나머지 값이 다르면 400 입니다.

    워커는 커넥션도 콜백 주소도 요청이 아니라 collections 행에서 뽑습니다
    (_CLAIM_ONE 의 JOIN). 다른 값을 받아 조용히 버리면 커넥션 A 에서 파일을
    가져오면서 B 로 접수됐다고 답하게 됩니다.
    """
    callback = "http://orchestrator.invalid/collections/callback"
    first = _accept(client, connection_ref, _items(2), callback_url=callback)
    collection_id = first["collection_id"]
    assert first["accepted_count"] == 2

    # **존재하는 다른 커넥션이어야 한다.** 없는 값이면 앞의 unknown_connection_ref
    # 에서 걸려서, 이 가드가 없어도 400 이 나온다. 그러면 아무것도 검증하지 않는 것이다.
    other_ref = _register(client, ftp_server, name="다른 원천")
    assert other_ref != connection_ref

    def _body(**overrides: object) -> dict[str, object]:
        body: dict[str, object] = {
            "job_connection_ref": connection_ref,
            "source_path": "/data",
            "callback_url": callback,
            "collection_id": collection_id,
            "items": _items(2, prefix="g"),
        }
        body.update(overrides)
        return body

    for field, value in (
        ("job_connection_ref", other_ref),
        ("source_path", "/other"),
        ("callback_url", "http://elsewhere.invalid/cb"),
        # 보내지 않은 것도 다른 값이다. null 로 덮어써서 콜백을 잃는 일이 없어야 한다.
        ("callback_url", None),
    ):
        response = client.post("/collections", json=_body(**{field: value}))

        assert response.status_code == 400, f"{field}={value!r}: {response.text}"
        body = response.json()
        assert body["code"] == "invalid_collect_request"
        # 어느 값이 어긋났는지 말한다. 없으면 부르는 쪽이 셋을 다 대조해야 한다.
        assert field in body["detail"], body["detail"]

    # 하나도 안 들어갔다.
    assert await _count_rows(pool, "collection_items") == 2

    # 저장된 값 그대로면 통과한다. 위 400 이 이어 붙이기가 아예 안 된다는 뜻이
    # 아니라는 짝이다.
    ok = client.post("/collections", json=_body())
    assert ok.status_code == 201, ok.text
    assert (ok.json()["accepted_count"], ok.json()["duplicate_count"]) == (2, 0)

    # 그리고 조회가 그 요청을 저장된 그대로 보여준다.
    found = client.get(f"/collections/{collection_id}")
    assert found.status_code == 200, found.text
    assert (
        found.json()
        | {
            "job_connection_ref": connection_ref,
            "source_path": "/data",
            "status": "running",
            "item_count": 4,
            "succeeded_count": 0,
            "failed_count": 0,
        }
        == found.json()
    ), found.json()
    # 콜백 주소는 토큰이 실려 올 수 있어 응답에 싣지 않는다.
    assert "callback_url" not in found.json()


async def test_an_unknown_collection_id_is_a_404(client: TestClient, connection_ref: str):
    """없는 요청 번호는 404 입니다.

    본문 값이 규격을 벗어난 것(400)과는 다른 사건입니다. 값은 멀쩡하고 그 요청이
    없는 것입니다. 호출하는 쪽은 다시 보내면 되는지를 그것으로 판단합니다.
    """
    missing = 999999999
    calls = [
        client.post(
            "/collections",
            json={
                "job_connection_ref": connection_ref,
                "source_path": "/data",
                "collection_id": missing,
                "items": _items(1),
            },
        ),
        client.get(f"/collections/{missing}"),
        client.get(f"/collections/{missing}/items"),
        client.post(f"/collections/{missing}/cancel"),
    ]

    assert [response.status_code for response in calls] == [404] * 4
    assert {response.json()["code"] for response in calls} == {"not_found"}


# ── 조회 ────────────────────────────────────────────────────────────
async def test_status_can_be_asked_by_file_ref_or_ticket_id(
    client: TestClient, connection_ref: str
):
    """부르는 쪽이 자기 키로 되짚을 수 있습니다."""
    accepted = _accept(client, connection_ref, _items(3))
    listed = client.get(f"/collections/{accepted['collection_id']}/items")
    assert listed.status_code == 200, listed.text
    tickets = [item["ticket_id"] for item in listed.json()["items"]]
    assert len(tickets) == 3

    by_ref = client.post("/collections/status", json={"file_refs": ["f-0", "f-1", "f-2"]})
    by_ticket = client.post("/collections/status", json={"ticket_ids": tickets})

    assert by_ref.status_code == 200, by_ref.text
    assert by_ticket.status_code == 200, by_ticket.text

    def _keyed(response) -> dict[int, dict]:
        return {report["ticket_id"]: report for report in response.json()["reports"]}

    # **같은 것을 가리킨다.** 두 경로가 다른 행을 읽으면 폴링하는 쪽이 어느
    # 키로 물었느냐에 따라 다른 답을 받는다.
    assert _keyed(by_ref) == _keyed(by_ticket)
    assert len(_keyed(by_ref)) == 3

    report = _keyed(by_ref)[tickets[0]]
    # 원천에 아직 못 닿은 항목은 queued 다. 그것을 그대로 말하는 것이 이 응답의
    # 일이다. 진행 중인 것을 끝난 것처럼 보이게 하면 호출하는 쪽이 다음 단계로 넘어간다.
    assert report["state"] == "queued"
    # 모르는 값을 채우지 않는다. 0 으로 채우면 0 바이트 파일과 구분되지 않는다.
    assert report["size_bytes"] is None
    assert report["source_hash"] is None
    assert report["error_code"] is None
    # 어떤 코드가 이 결과를 만들었는지 답할 수 없으면 계보가 사후 추정이 된다.
    assert report["component_version"]


async def test_asking_for_too_many_tickets_is_rejected(client: TestClient, connection_ref: str):
    """조회 상한을 넘기면 400 입니다."""
    _accept(client, connection_ref, _items(_MAX_ITEMS))

    for payload in (
        {"ticket_ids": list(range(1, _MAX_TICKETS + 2))},
        {"file_refs": [f"f-{index}" for index in range(_MAX_TICKETS + 1)]},
    ):
        response = client.post("/collections/status", json=payload)

        assert response.status_code == 400, response.text
        body = response.json()
        assert body["code"] == "invalid_collect_request"
        assert str(_MAX_TICKETS) in body["detail"]

    # 상한 안쪽은 통과한다. 위 400 이 조회가 아예 안 된다는 뜻이 아니라는 것을 함께 확인한다.
    ok = client.post(
        "/collections/status",
        json={"file_refs": [f"f-{index}" for index in range(_MAX_TICKETS)]},
    )
    assert ok.status_code == 200, ok.text
    assert len(ok.json()["reports"]) == _MAX_TICKETS


# ── 취소 ────────────────────────────────────────────────────────────
async def test_cancelling_marks_queued_items(
    client: TestClient, connection_ref: str, pool: asyncpg.Pool
):
    """취소는 대기 항목만 바꿉니다."""
    accepted = _accept(client, connection_ref, _items(3))
    collection_id = accepted["collection_id"]

    # 워커가 하나를 물고 있는 상태를 만든다. 이 항목을 취소가 건드리면
    # 전송 중인 파일이 오브젝트 스토리지에 잘린 채 남는다.
    async with pool.acquire() as conn:
        moving = await conn.fetchval(
            "UPDATE ardp.collection_items SET status = 'running', claimed_at = now() "
            "WHERE ticket_id = (SELECT min(ticket_id) FROM ardp.collection_items "
            "WHERE collection_id = $1) RETURNING file_ref",
            collection_id,
        )
    assert moving == "f-0", "전제가 깨졌다. 진행 중인 항목을 만들지 못했다"

    response = client.post(f"/collections/{collection_id}/cancel")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["cancelled_count"] == 2
    # 요청 자체도 취소로 남는다. 항목만 바꾸면 조회가 계속 진행 중으로 보여준다.
    assert body["status"] == "cancelled"

    assert await _statuses(pool, collection_id) == {
        "f-0": "running",
        "f-1": "cancelled",
        "f-2": "cancelled",
    }

    # 두 번 눌러도 이미 바뀐 것을 다시 세지 않는다.
    again = client.post(f"/collections/{collection_id}/cancel")
    assert again.status_code == 200, again.text
    assert again.json()["cancelled_count"] == 0

    assert client.post(f"/collections/{collection_id + 1000}/cancel").status_code == 404


# ── 스토리지가 없을 때 ──────────────────────────────────────────────
async def test_collection_api_is_503_without_storage(client_without_storage: TestClient):
    """오브젝트 스토리지 설정이 없으면 수집만 503 입니다.

    서비스는 뜨고 커넥션 관리와 스캔은 정상 동작합니다.
    """
    client = client_without_storage
    calls = [
        client.post(
            "/collections", json={"job_connection_ref": "1", "source_path": "/", "items": _items(1)}
        ),
        client.post("/collections/status", json={"file_refs": ["f-0"]}),
        client.get("/collections/1"),
        client.get("/collections/1/items"),
        client.post("/collections/1/cancel"),
    ]

    assert [response.status_code for response in calls] == [503] * 5
    # 상태 코드만 보면 뒤쪽 컴포넌트가 죽은 경우와 구분되지 않는다. code 가 무엇을
    # 고쳐야 하는지 말한다.
    assert {response.json()["code"] for response in calls} == {"storage_not_configured"}
    assert all("CONNECTOR_S3_ENDPOINT" in response.json()["detail"] for response in calls)


async def test_connections_still_work_without_storage(
    client_without_storage: TestClient, ftp_server: FtpFixture
):
    """위 검사의 짝입니다. 503 이 다른 기능까지 막지 않는지 봅니다."""
    client = client_without_storage

    assert client.get("/health").status_code == 200

    ref = _register(client, ftp_server, name="스토리지 없이 등록")
    assert client.get(f"/connections/{ref}").status_code == 200
    assert client.get("/connections").json()["total"] == 1

    started = client.post("/scans", json={"connection_id": int(ref)})
    assert started.status_code == 202, started.text
    assert client.get(f"/scans/{started.json()['scan_id']}").status_code == 200


# ── 배선 ────────────────────────────────────────────────────────────
async def test_the_lifespan_runs_the_collect_runner(postgres_dsn: str, pool: asyncpg.Pool):
    """**러너는 lifespan 이 띄운다.** 안 띄우면 접수만 되고 아무도 안 옮긴다.

    이 검사가 없으면 배선을 지워도 나머지 API 검사는 전부 통과한다. 접수도
    조회도 취소도 러너 없이 되기 때문이다. 항목은 queued 인 채로 영원히 남고,
    그 사실을 아무도 모른다.

    `idle_runner` 를 쓰지 않는다. 여기서 확인하려는 것이 바로 그 루프다.
    """
    app = create_app(_settings(postgres_dsn))
    with TestClient(app) as started:
        runner = started.app.state.collect_runner
        assert isinstance(runner, CollectRunner)
        # 전송 루프와 보고 루프가 둘 다 떠 있다. 하나만 띄우면 옮기기는 하는데
        # 콜백이 영원히 안 가거나, 그 반대가 된다.
        assert runner._loop_task is not None and not runner._loop_task.done()
        assert runner._report_task is not None and not runner._report_task.done()

    # 종료가 둘 다 거둔다. 안 거두면 풀이 닫힌 뒤 그 루프가 계속 DB 를 두드린다.
    assert runner._loop_task is None
    assert runner._report_task is None


async def test_the_collect_runner_stays_down_without_storage(postgres_dsn: str, pool: asyncpg.Pool):
    """스토리지가 없으면 워커를 띄우지 않습니다.

    옮길 곳이 없는데 항목을 집으면 전부 storage_failed 가 되고, 그것은 아직이
    아니라 실패로 적혀 되돌릴 수 없습니다. 접수도 같은 판단으로 막혀 있으니
    큐가 늘지도 않습니다. 기다리는 편이 옳습니다.

    이 검사가 없으면 그 판단이 코드에만 있고 아무도 지키지 않는다.
    """
    settings = _settings(postgres_dsn, s3_endpoint="", s3_access_key="", s3_secret_key="")
    app = create_app(settings)
    with TestClient(app) as started:
        runner = started.app.state.collect_runner
        # 러너 객체는 있고 실행만 하지 않는다. 설정이 채워지면 그때 기동한다.
        assert isinstance(runner, CollectRunner)
        assert runner._loop_task is None
        assert runner._report_task is None
