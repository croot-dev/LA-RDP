"""헬스 체크 라우트. 하위 컴포넌트 상태는 미포함."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

from fastapi import APIRouter

from .schemas import HealthOut

router = APIRouter(tags=["system"])

#: 계약(`contracts/interface.md`)이 사용하는 이름. 패키지 이름과 상이.
COMPONENT = "ardp-governance"

#: 여는 실행 모듈. `api/snapshot.py` · `api/proposals_run.py` 의 경로와 같아야 한다 —
#: 오케스트레이터가 보내기 전에 본다. 여기 없으면 그 모듈로는 보내지 않는다.
RUNS = ("policy_snapshot", "proposal_import")


def component_version() -> str:
    """설치된 배포판의 버전. 배포명이 `COMPONENT` 와 다르면 `"unknown"`."""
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
