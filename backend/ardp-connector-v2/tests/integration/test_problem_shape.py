"""**오류 응답도 계약이다.** 형식이 두 벌이면 화면이 구분하지 못한다."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def test_a_non_numeric_id_in_the_path_is_problem_json(client: TestClient):
    response = client.get("/connections/이건-정수가-아니다")

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "invalid_request"


def test_a_non_numeric_id_in_the_body_is_problem_json(client: TestClient):
    response = client.post("/scans", json={"connection_id": "not-a-number"})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"
    # 어느 필드가 틀렸는지 없으면 사람이 어디를 고칠지 모른다.
    assert response.json()["errors"]


def test_a_missing_required_field_is_problem_json(client: TestClient):
    response = client.post("/scans", json={})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


def test_a_domain_error_still_uses_its_own_code(client: TestClient):
    """이 처리기가 도메인 오류를 가로채면 안 된다. 그것은 다른 사건이다."""
    response = client.get("/connections/999999999")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_a_validation_error_does_not_echo_the_password_back(client: TestClient):
    """**검증 실패 응답이 자격증명을 되돌려 보내지 않는다.**

    pydantic 의 `missing` 오류는 `input` 에 틀린 필드가 아니라 본문 전체를 담는다.
    그것을 그대로 내보내면, 등록 폼에서 비밀번호를 친 채 필수 항목 하나를 빠뜨린
    사용자에게 그 비밀번호가 평문으로 돌아간다. 그리고 프론트의 에러 리포터나
    프록시 로그처럼 우리가 관리하지 않는 곳에 복사된다.

    저장은 암호화하고 응답 모델에서는 필드 자체를 없앴는데, 그 방벽을 검증 실패
    경로 하나가 통째로 우회하고 있었다.
    """
    secret = "SUPER_SECRET_PW"  # noqa: S105 (유출되는지 확인하려고 일부러 넣는 값이다)

    response = client.post(
        "/connections",
        # connection_type 이 빠졌다. 등록 폼에서 흔한 실수다.
        json={"name": "고객상담 NAS", "config": {"host": "h"}, "secret": secret},
    )

    assert response.status_code == 422
    assert secret not in response.text, "422 응답에 평문 비밀번호가 들어 있다"

    # 어느 필드가 잘못됐는지는 그대로 알 수 있어야 한다.
    first = response.json()["errors"][0]
    assert first["loc"] == ["body", "connection_type"]
    assert "input" not in first


def test_an_unexpected_exception_is_still_problem_json(
    settings: Settings, pool: asyncpg.Pool, monkeypatch: pytest.MonkeyPatch
):
    """**예상 못 한 예외도 problem+json 으로 나가야 한다.**

    처리기가 `ConnectorError` 와 `RequestValidationError` 뿐이면 나머지는
    Starlette 기본 처리기로 가서 problem+json 이 아닌 맨 500이 되고, `code` 가
    없어 화면이 분기할 수 없다. 그리고 응답 본문에는 원래 예외 메시지가
    나가면 안 된다. 내부 사정이 그대로 노출되기 때문이다.

    **`client` 픽스처를 안 쓰고 `raise_server_exceptions=False` 로 직접 연다.**
    우리 핸들러는 이미 500/problem+json 응답을 만들어 보냈지만,
    `ServerErrorMiddleware` 는 로그와 가시성을 위해 원래 예외를 항상 다시
    던진다 (Starlette 의 문서화된 동작). 기본 `TestClient` 는 그것을 파이썬
    예외로 다시 올려서 테스트를 실패시킨다. 실제 클라이언트가 받는 응답과는
    다른 이야기다.
    """
    secret_detail = "psycopg2.OperationalError: 절대 응답에 나가면 안 된다"  # noqa: S105 (유출 여부를 확인하는 값이다)

    async def _raise(self: object, connection_id: int) -> None:
        raise RuntimeError(secret_detail)

    monkeypatch.setattr("connector.services.connections.ConnectionService.get", _raise)

    app = create_app(settings)
    with TestClient(app, raise_server_exceptions=False) as unsafe_client:
        response = unsafe_client.get("/connections/1")

    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "internal_error"
    assert secret_detail not in response.text


def test_an_unknown_path_is_problem_json(client: TestClient):
    """라우팅 단계의 오류도 같은 모양이어야 합니다.

    화면은 `code` 로 분기하도록 만들어져 있습니다. 오타 난 URL 하나 때문에
    처리하지 못하는 응답을 받으면, 프론트는 그 경우만 따로 다뤄야 합니다.
    """
    response = client.get("/그런경로없다")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "not_found"


def test_a_wrong_method_is_problem_json(client: TestClient):
    """메서드가 안 맞는 것과 경로가 없는 것은 다른 사건이라 `code` 도 다릅니다."""
    response = client.put("/connections")

    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"
    # Starlette 이 붙이는 Allow 헤더를 잃지 않아야 합니다.
    assert "allow" in {name.lower() for name in response.headers}
