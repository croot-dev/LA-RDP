"""거버넌스 HTTP 진입점. `ARDP_GOVERNANCE_PORT`(기본 8103)에서 수신.

파이프라인 표면은 다른 컴포넌트와 같다 — `GET /health` 와 `POST /v1/policy_snapshot/execute`
(판 스냅샷 gov.json 을 output_uri 밑에 쓰고 콜백) · `POST /v1/proposal_import/execute`
(의미 분석의 candidates.json 을 후보로 등록하고 콜백). 판정 요청의 스키마는 `contracts/interface.md`
에 아직 없다. 계약 없이 구현하면 확정된 규격과 불일치하고, 그 시점에는 호출부가 이미
존재한다. 판정은 `bundle.py` 의 `BundleGovernance` 가 이미 수행하므로
계약 확정 시 라우터만 추가한다.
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
    """FastAPI 애플리케이션을 만든다.

    기동 시점에 Postgres 연결을 시도하지 않는다. 형제 컴포넌트가 없어도 단독
    기동이 가능해야 하며(CLAUDE.md 0장), DB 지연 기동과 자체 기동 실패는 다른
    사실이기 때문.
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
    """`ardp-governance` 명령의 진입점이다.

    포트를 코드에 고정하면 컴포넌트 교체가 `.env` 한 줄이라는 전제가 무효가
    되므로 설정에서 읽는다 (규칙 1).
    """
    import uvicorn

    settings = GovernanceSettings()
    uvicorn.run(
        app,
        host="0.0.0.0",  # noqa: S104 — 컨테이너 외부에서 접근 필요
        port=settings.governance_port,
        log_level=settings.log_level.lower(),
    )
