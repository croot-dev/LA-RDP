"""커넥터 자신의 상태만 응답하는 헬스 체크 라우트다. DB 나 다른 컴포넌트 상태는 확인하지 않는다."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from src.repositories.health import ping
from src.schemas import HealthOut
from src.services.collect import component_version

router = APIRouter(tags=["system"])

#: 헬스 체크 응답의 컴포넌트 이름이다. 루트 `contracts/interface.md` 의 `GET /health` 응답 규격에서
#: 쓰는 이름이며 패키지 이름과 다르다.
COMPONENT = "ardp-connector"

#: 커넥터가 제공하는 모듈 목록이다. 오케스트레이터가 파이프라인 정의와 대조한다.
RUNS = ["main"]


@router.get("/health", summary="헬스 체크", response_model=HealthOut)
def health() -> HealthOut:
    """프로세스가 살아 있는지 확인합니다.

    저장소 등 의존 자원의 상태는 보지 않고 프로세스 생존만 답합니다. 여기서
    DB 연결까지 확인하면 DB가 잠깐 끊기는 순간 정상 동작 중인 프로세스가
    재시작 대상으로 오인될 수 있습니다. 요청을 실제로 처리할 수 있는지는
    `GET /ready` 로 확인하세요.

    `runs` 는 이 컴포넌트가 여는 모듈 이름입니다. `POST /{이름}/execute` 로 부릅니다.
    """
    return HealthOut(
        status="ok", component=COMPONENT, component_version=component_version(), runs=RUNS
    )


@router.get("/ready", summary="준비 상태 확인")
async def ready(request: Request) -> dict[str, str]:
    """요청을 받을 준비가 됐는지 확인합니다.

    저장소(Postgres) 연결을 시도해 그 결과로 응답하며, 연결에 실패하면
    503을 반환합니다. `GET /health` 와는 다른 질문입니다. `/health` 는
    프로세스가 살아 있는지를 보고, `/ready` 는 지금 요청을 처리할 수
    있는지를 봅니다.
    """
    try:
        await ping(request.app.state.pool)
    except Exception as exc:  # noqa: BLE001 (어떤 예외든 아직 받을 수 없다고 답한다)
        raise HTTPException(
            status_code=503, detail=f"저장소에 닿지 못한다: {type(exc).__name__}"
        ) from exc
    return {"status": "ready"}
