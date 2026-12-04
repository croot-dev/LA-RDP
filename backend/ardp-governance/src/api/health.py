"""`GET /health` 라우트. 의존 자원 상태는 미포함."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from fastapi import APIRouter

from .schemas import HealthOut

router = APIRouter(tags=["system"])

#: 계약(`contracts/interface.md`)상 컴포넌트 이름. 배포명과 같고 import 패키지명(`src`)과는 상이.
COMPONENT = "ardp-governance"

#: 실행 모듈 목록. `api/snapshot.py` · `api/proposals_run.py` 의 경로와 일치 필요.
#: 오케스트레이터가 전송 전 `/health` 의 `runs` 로 확인하고, 없는 모듈로는 미전송.
RUNS = ("policy_snapshot", "proposal_import")


def component_version() -> str:
    """설치된 배포판(`COMPONENT`)의 버전. 미설치 시 `"unknown"`."""
    try:
        return version(COMPONENT)
    except PackageNotFoundError:
        return "unknown"


@router.get("/health", summary="헬스 체크", response_model=HealthOut)
def health() -> HealthOut:
    """프로세스 생존 여부를 응답합니다.

    Postgres 등 의존 자원의 상태는 확인하지 않고 프로세스 생존만 응답합니다.
    여기서 DB 연결까지 확인하면 DB가 일시적으로 끊기는 순간 정상 동작 중인
    프로세스가 재시작 대상으로 오인됩니다. 의존 자원을 항목별로 확인하려면
    `python -m src doctor` 를 사용합니다.
    """
    return HealthOut(
        status="ok", component=COMPONENT, component_version=component_version(), runs=list(RUNS)
    )
