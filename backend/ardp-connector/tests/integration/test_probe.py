"""연결 테스트는 접속하지 못해도 200 을 반환한다 (spec 10장)."""

from __future__ import annotations

import json
from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import Settings
from tests.integration.conftest import FtpFixture


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def config_of(ftp: FtpFixture, base_path: str = "/") -> dict:
    return {"host": ftp.host, "port": ftp.port, "base_path": base_path, "username": ftp.user}


def test_testing_a_connected_source_does_not_save_anything(
    client: TestClient, ftp_server: FtpFixture
):
    """등록하기 전에 눌러 보는 버튼이고, 아무것도 저장하지 않는다."""
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    )

    assert response.status_code == 200
    assert response.json()["connected"] is True
    assert response.json()["latency_ms"] >= 0
    assert client.get("/connections").json()["items"] == []


def test_being_unconnected_is_a_200_not_a_5xx(client: TestClient, ftp_server: FtpFixture):
    """**테스트해 봤는데 되지 않았다는 것도 정상 응답이다.**

    5xx 로 만들면 화면이 서버가 고장 난 것으로 보여준다. 실제로는 고객의 설정 문제인데도 그렇다.
    """
    broken = config_of(ftp_server) | {"port": 1}

    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": broken,
            "secret": "x",
        },
    )

    assert response.status_code == 200
    assert response.json()["connected"] is False
    assert response.json()["detail"]


def test_a_wrong_password_is_also_a_200(client: TestClient, ftp_server: FtpFixture):
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": "틀린비밀번호",
        },
    )

    assert response.status_code == 200
    assert response.json()["connected"] is False


def test_probing_a_path_that_is_not_there_fails_even_though_login_works(
    client: TestClient, ftp_server: FtpFixture
):
    """연결 테스트는 **두 단계**다. 접속되는지, 그리고 이 경로를 쓸 수 있는지다 (spec 9장)."""
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
            "path": "/없는폴더",
        },
    )

    assert response.status_code == 200
    assert response.json()["connected"] is False
    assert response.json()["path_checked"] is True


def test_a_successful_test_is_reported_as_ok(client: TestClient, ftp_server: FtpFixture):
    """`code` 는 성공에도 값이 있습니다.

    `str | None` 으로 두면 화면이 `code` 를 볼 때마다 null 검사를 먼저 해야 합니다.
    """
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    )

    assert response.json()["connected"] is True
    assert response.json()["code"] == "ok"


def test_a_wrong_password_is_reported_as_auth_failed(client: TestClient, ftp_server: FtpFixture):
    """**무엇을 고쳐야 하는지가 `code` 하나로 나와야 합니다.**

    지금은 `connected: false` 뿐이라 화면이 안내 문구를 고르려면 `detail` 의
    "530 Login incorrect" 를 파싱해야 합니다. 그런데 `detail` 은 스키마에
    분기 조건으로 쓰지 말라고 적혀 있는 문자열입니다.
    """
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": "틀린비밀번호",
        },
    )

    assert response.json()["connected"] is False
    assert response.json()["code"] == "auth_failed"


def test_a_missing_path_is_reported_as_path_not_found(client: TestClient, ftp_server: FtpFixture):
    """**FTP 는 예외의 종류로 인증 실패와 경로 없음을 구분하지 못합니다.**

    둘 다 `error_perm` 이고 응답 코드만 530 · 550 으로 갈립니다. 그래서 어느
    명령에서 발생했는지로 구분합니다. 이 테스트와 위 테스트가 다른 code 를 요구하는
    것이 그 구분을 강제합니다.
    """
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
            "path": "/없는폴더",
        },
    )

    assert response.json()["connected"] is False
    assert response.json()["code"] == "path_not_found"


def test_a_closed_port_is_reported_as_unreachable(client: TestClient, ftp_server: FtpFixture):
    """붙지도 못한 것은 자격증명 문제가 아닙니다. 고칠 곳이 host 와 port 입니다."""
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server) | {"port": 1},
            "secret": ftp_server.password,
        },
    )

    assert response.json()["connected"] is False
    assert response.json()["code"] == "unreachable"


def test_probing_never_opens_a_data_connection(
    client: TestClient, ftp_server: FtpFixture, monkeypatch
):
    """**연결 테스트는 목록을 읽지 않습니다.**

    예전에는 `NLST` 로 그 디렉터리의 이름을 전부 받아 개수를 세었습니다. 항목이
    수백만 개인 원천에서는 연결 테스트 버튼 한 번이 그 전부를 전송받게 됩니다.
    PostgreSQL 쪽은 `count(*)` 한 행이라 항목 수와 무관한데, FTP 만 원천 크기에
    비례하는 비대칭이 있었습니다.

    `transfercmd` 는 FTP 에서 데이터 커넥션을 여는 유일한 통로입니다.
    `NLST`·`LIST`·`RETR` 이 전부 여기를 지나가고, `cwd` 는 지나가지 않습니다.
    그래서 이것을 감시하면 목록 읽기가 다시 들어온 것을 이름과 무관하게 잡을 수 있습니다.
    """
    import ftplib

    opened: list[str] = []
    real = ftplib.FTP.transfercmd

    def watch(self, cmd, *args, **kwargs):
        opened.append(cmd)
        return real(self, cmd, *args, **kwargs)

    monkeypatch.setattr(ftplib.FTP, "transfercmd", watch)

    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
            "path": "/",
        },
    )

    assert response.status_code == 200
    assert response.json()["connected"] is True
    assert opened == [], f"연결 테스트가 데이터 커넥션을 열었다: {opened}"


def test_testing_a_saved_connection_records_the_status(client: TestClient, ftp_server: FtpFixture):
    """등록된 커넥션을 시험하면 목록의 상태가 바뀐다. 목업의 응답 96ms 표시가 이 값이다."""
    created = client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    ).json()
    assert created["status"] == "unverified"

    client.post(f"/connections/{created['connection_id']}/test")

    after = client.get(f"/connections/{created['connection_id']}").json()
    assert after["status"] == "ok"
    assert after["last_tested_at"] is not None
    assert after["last_latency_ms"] >= 0


#: 원천이 옮겨 가거나 포트가 막혀서 못 쓰게 된 커넥션이다. **API 로는 못 만든다** —
#: 등록도 수정도 실제로 붙어 보기 때문이다. 그래서 저장소를 지나 SQL 로 직접 넣는다.
_UNREACHABLE = {"host": "127.0.0.1", "port": 1, "base_path": "/", "username": "u"}


async def break_the_stored_source(pool: asyncpg.Pool, connection_id: int) -> None:
    await pool.execute(
        "UPDATE ardp.con_connections SET config = $2::jsonb WHERE connection_id = $1::bigint",
        connection_id,
        json.dumps(_UNREACHABLE),
    )


async def test_a_failed_test_records_the_error_the_screen_shows(
    client: TestClient, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """목업의 401 Unauthorized 자리에 들어갈 값이다.

    **등록한 뒤에 고장 낸다.** 등록은 실제로 붙어 봐야 통과하므로 처음부터 못 붙는
    값으로는 만들 수 없다. 서버가 옮겨 가거나 포트가 막혀서 쓰던 커넥션이 못 쓰게
    되는 상황이 실제로도 이 순서다.
    """
    created = client.post(
        "/connections",
        json={
            "name": "가",
            "connection_type": "ftp",
            "direction_type": "source",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    ).json()
    await break_the_stored_source(pool, created["connection_id"])

    client.post(f"/connections/{created['connection_id']}/test")

    after = client.get(f"/connections/{created['connection_id']}").json()
    assert after["status"] == "error"
    assert after["last_error"]


async def test_probing_a_saved_connection_with_a_stale_config_is_422_not_500(
    client: TestClient, pool: asyncpg.Pool
):
    """`config` 가 지금 드라이버 모델과 안 맞는 행에 연결 테스트를 누르면 422 다.

    드라이버가 필드를 바꾼 뒤에도 예전 config 를 가진 행은 DB 에 남는다.
    그런 행에 `model_validate` 를 무방비로 부르면 500 이 되는데, 실제로는
    이 커넥션의 접속 정보가 지금 드라이버와 맞지 않는다는 것은 고칠 수 있는
    문제다.
    """
    async with pool.acquire() as conn:
        connection_id = await conn.fetchval(
            "INSERT INTO ardp.con_connections (name, connection_type, config) "
            "VALUES ($1, $2, $3::jsonb) RETURNING connection_id",
            "깨진 커넥션",
            "ftp",
            "{}",
        )

    response = client.post(f"/connections/{connection_id}/test")

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"


def test_a_slow_source_becomes_warning_not_ok(
    client: TestClient, ftp_server: FtpFixture, settings: Settings, pool: asyncpg.Pool
):
    """목업의 응답 지연 1.8초가 확인 필요로 표시되는 경우다 (spec 6장).

    브리프 원안은 `app.state.pool = client.app.state.pool` 로 풀을 주입했지만,
    `TestClient` 는 ASGI 앱을 **별도 스레드·별도 이벤트 루프**에서 돌린다.
    asyncpg 커넥션은 자신을 만든 루프에 묶여 있어서 다른 루프로 옮기면
    `RuntimeError`/`InterfaceError` 가 난다 (Task 5 에서 확인됨). 그래서 `client`
    fixture 와 똑같은 방식으로 `create_app` 에 새 설정만 주고, 앱이 자기 풀을
    스스로 열게 한다. `pool` fixture 를 받아 스키마가 미리 준비돼 있음만 보장한다.
    """
    settings_with_tight_budget = settings.model_copy(update={"probe_warn_latency_ms": 0})
    app = create_app(settings_with_tight_budget)
    with TestClient(app) as tight:
        created = tight.post(
            "/connections",
            json={
                "name": "느린 NAS",
                "connection_type": "ftp",
                "direction_type": "source",
                "config": config_of(ftp_server),
                "secret": ftp_server.password,
            },
        ).json()

        tight.post(f"/connections/{created['connection_id']}/test")

        assert tight.get(f"/connections/{created['connection_id']}").json()["status"] == "warning"


# ── 테스트가 등록과 같은 판정을 한다 ────────────────────────────────


def test_a_test_needs_a_direction(client: TestClient, ftp_server: FtpFixture):
    """**어느 방향으로 쓸지 모르면 무엇을 확인할지도 정할 수 없다.**

    전에는 이 필드를 모르는 키로 조용히 버렸다. 그래서 목적지로 쓸 값을
    보내도 읽기만 확인하고 `ok` 가 나갔고, 쓰기는 등록을 눌러야 알 수 있었다.
    """
    response = client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    )

    assert response.status_code == 422


def test_testing_a_destination_actually_writes(client: TestClient, readonly_ftp_server: FtpFixture):
    """읽기는 되고 쓰기만 안 되는 서버다. 방향을 봐야 갈린다."""
    body = {
        "connection_type": "ftp",
        "direction_type": "source",
        "config": config_of(readonly_ftp_server),
        "secret": readonly_ftp_server.password,
    }

    as_source = client.post("/connections/test", json=body | {"direction_type": "source"})
    as_destination = client.post("/connections/test", json=body | {"direction_type": "destination"})

    assert as_source.json()["connected"] is True
    assert as_destination.json()["connected"] is False


def test_the_test_leaves_nothing_behind(client: TestClient, ftp_server: FtpFixture):
    """쓰기를 시험해도 목적지에 흔적이 남지 않는다."""
    client.post(
        "/connections/test",
        json={
            "connection_type": "ftp",
            "direction_type": "destination",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    )

    assert list(ftp_server.root.iterdir()) == []


@pytest.mark.asyncio
async def test_testing_a_saved_connection_uses_its_stored_direction(
    client: TestClient, pool: asyncpg.Pool, readonly_ftp_server: FtpFixture
):
    """저장된 커넥션은 방향을 다시 받지 않는다 — 등록할 때 정해진 것이 있다.

    이 행은 API 로 만들 수 없다. 등록이 쓰기를 확인하기 때문이다. 원천 서버가
    나중에 쓰기 권한을 잃는 상황이 실제로는 이 모양이다.
    """
    connection_id = await pool.fetchval(
        "INSERT INTO ardp.con_connections"
        " (name, connection_type, direction_type, config, secret)"
        " VALUES ('적재 NAS', 'ftp', 'destination', $1::jsonb, $2) RETURNING connection_id",
        json.dumps(config_of(readonly_ftp_server)),
        readonly_ftp_server.password,
    )

    result = client.post(f"/connections/{connection_id}/test").json()

    assert result["connected"] is False
    after = client.get(f"/connections/{connection_id}").json()
    assert after["status"] == "error"
