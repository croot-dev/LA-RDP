"""/health 와 /ready 는 서로 다른 질문에 답한다 (spec §10).

합치면 DB 가 잠깐 끊길 때 쿠버네티스가 멀쩡한 파드를 죽인다.
"""

import asyncpg
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from connector.api.app import create_app
from connector.config import Settings


def test_health_answers_without_touching_the_database():
    """liveness 는 프로세스가 살아 있는지만 확인하고, 의존물은 보지 않는다."""
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    # 모든 컴포넌트가 같은 모양이다 (루트 contracts/interface.md 2.1절). 오케스트레이터가
    # `runs` 로 파이프라인 표와 대조한다.
    assert body["status"] == "ok"
    assert body["component"] == "ardp-connector"
    assert body["component_version"]
    assert body["runs"] == ["main"]


def test_ready_needs_the_database(settings: Settings, pool: asyncpg.Pool):
    """readiness 는 **의존물까지 확인한다.** liveness 와는 다른 질문이다.

    `pool` 은 스키마를 미리 만들어 둔다. 앱은 `TestClient` 의 별도
    이벤트루프에서 자기 풀을 새로 연다 (loop-bound 라 그대로 건넬 수 없다).
    """
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.get("/ready").json() == {"status": "ready"}


async def test_ready_says_503_when_the_database_is_gone(settings: Settings, pool: asyncpg.Pool):
    """닫힌 풀은 **아직 요청을 받을 수 없다는 뜻(503)**이지 고장(5xx)이 아니다.

    **이 테스트가 풀을 닫는다.** `pool` 픽스처는 테스트마다 새로 만들어지고
    정리 단계가 이미 닫힌 풀을 견디므로(Step 11) 다른 테스트에 영향이 없다.

    **이 테스트는 lifespan 을 실행하지 않는다.** `ASGITransport` 는 lifespan 이벤트를
    보내지 않는다. `/ready` 가 `app.state.pool` 만 보기 때문에 성립하는 것이고,
    다른 `app.state.*` 를 쓰는 경로를 여기서 시험하면 안 된다.
    """
    app = create_app(settings)
    app.state.pool = pool
    await pool.close()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get("/ready")).status_code == 503
