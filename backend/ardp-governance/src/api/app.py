"""Governance HTTP 진입점. `ARDP_GOVERNANCE_PORT`(기본 8103)에서 수신.

파이프라인 표면은 다른 컴포넌트와 같음. `GET /health`, `POST /v1/policy_snapshot/execute`
(판 스냅샷), `POST /v1/proposal_import/execute`(제안 가져오기). 그 밖에 화면용 관리
API(용어 · 규칙 · 후보 · 관계 · GD 그룹) 제공.

판정 요청 라우트는 없음. `contracts/interface.md` 에 스키마가 없어, 먼저 구현하면 확정
규격과 어긋난 호출부가 생기기 때문. 계약 확정 시 `bundle.py` 를 연결하고 라우터 추가.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ..db import create_pool
from ..settings import GovernanceSettings
from . import (
    candidates,
    gd_groups,
    gd_tables,
    health,
    problem,
    proposals_run,
    relations,
    rules,
    snapshot,
    terms,
)

_DESCRIPTION = """
표준용어와 변형표현을 관리하고, 판정과 근거를 함께 반환한다.

판정만 보관하면 감사 시점에 등급 산정 사유를 답변 불가. 적용된 규칙과 정책
버전, 판정 대상이 판정과 동일한 레코드에 있어야 한다.
""".strip()


def create_app() -> FastAPI:
    """FastAPI 애플리케이션.

    기동 시점에 Postgres 미접속. DB 없이도 단독 기동이 가능해야 하고(CLAUDE.md 0장),
    DB 지연 기동과 자체 기동 실패는 다른 사실이기 때문. lifespan 에서 연결 풀과
    GD 상태 확인 작업(`gd_groups.monitor`)을 시작하고 종료 시 정리.
    """
    settings = GovernanceSettings()

    @asynccontextmanager
    async def lifespan(started: FastAPI) -> AsyncIterator[None]:
        pool = create_pool(settings.pg_dsn)
        started.state.pool = pool
        monitor_task = asyncio.create_task(gd_groups.monitor(started))
        try:
            yield
        finally:
            monitor_task.cancel()
            try:
                await monitor_task
            except asyncio.CancelledError:
                pass
            pool.close()

    app = FastAPI(
        title="ARDP Governance",
        version="0.1.0",
        description=_DESCRIPTION,
        lifespan=lifespan,
    )
    problem.install(app)
    app.include_router(health.router)
    app.include_router(terms.router)
    app.include_router(rules.router)
    app.include_router(candidates.router)
    app.include_router(relations.router)
    app.include_router(gd_groups.router)
    app.include_router(gd_tables.router)
    app.include_router(snapshot.router)
    app.include_router(proposals_run.router)
    return app


app = create_app()


def main() -> None:
    """`ardp-governance` 명령의 진입점.

    포트 · 로그 레벨은 설정에서 읽음. 포트를 코드에 고정하면 컴포넌트 교체가 `.env`
    한 줄이라는 전제가 무효가 되기 때문(규칙 1).
    """
    import uvicorn

    settings = GovernanceSettings()
    uvicorn.run(
        app,
        host="0.0.0.0",  # noqa: S104 — 컨테이너 외부에서 접근 필요
        port=settings.governance_port,
        log_level=settings.log_level.lower(),
    )
