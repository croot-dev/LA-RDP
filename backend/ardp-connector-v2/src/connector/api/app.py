"""FastAPI 조립. **조립은 여기서만 한다.** 서비스는 포트만 알고 어댑터는 자기 일만 안다."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from connector.api import collections, connection_types, connections, health, problem, scans
from connector.config import Settings, get_settings
from connector.db import create_pool
from connector.logging import configure, request_id_middleware
from connector.repositories.scans import ScanRepository
from connector.services.collections import CollectRunner
from connector.services.scans import ScanRunner
from connector.storage import ObjectStore

_log = logging.getLogger("connector.api")

#: Swagger 첫 화면에 그대로 표시된다. **이것을 읽는 사람은 화면 개발자다.**
#: 우리끼리 쓰는 설계 용어가 아니라, 이 API 로 무엇을 할 수 있는지를 적는다.
_DESCRIPTION = """데이터 원천에 접속해 **무엇이 있는지 목록을 만들고,
고른 것을 옮겨 주는 서비스**입니다.

스캔은 이름 · 경로 · 크기 · 수정일 같은 **목록 정보만** 모읍니다. 파일이나
테이블의 내용을 실제로 옮기는 것은 수집(`/collections`)입니다.

### 쓰는 순서

1. `GET /connection-types` 로 등록 폼에 어떤 입력칸이 필요한지 받아옵니다.
2. `POST /connections/test` 로 등록하기 전에 접속이 되는지 확인합니다.
3. `POST /connections` 로 커넥션을 등록합니다.
4. `POST /scans` 로 스캔을 요청합니다. 즉시 응답하고 수집은 백그라운드에서 진행합니다.
5. `GET /scans/{scan_id}` 로 진행 상태를 주기적으로 조회합니다.
6. `GET /scans/{scan_id}/items` 로 수집된 항목 목록을 조회합니다.

### 알아 둘 것

- **연결 테스트는 실패해도 200 입니다.** 성공 여부는 응답의 `connected` 로 판단하세요.
- **오류 응답은 RFC 9457 형식입니다.** 화면은 `code` 로 분기하세요.
  `detail` 문구는 예고 없이 바뀔 수 있습니다.
- **스캔 실패는 HTTP 응답으로 오지 않습니다.** 백그라운드에서 일어나므로
  `GET /scans/{scan_id}` 의 `status` 와 `error` 로 확인합니다.

### 수집

`POST /collections` 로 파일 목록을 넘기면 파일마다 티켓이 발행되고, 워커가
원천에서 읽어 오브젝트 스토리지에 올립니다. 결과는 `POST /collections/status`
로 묻거나 접수할 때 준 `callback_url` 로 받습니다.

**오브젝트 스토리지 설정이 없으면 `/collections` 만 503 입니다.** 커넥션
관리와 스캔은 그대로 동작합니다.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # 설정 해석도 여기서 한다. /health 처럼 기동 여부만 확인하는 요청은 실제
        # 설정(.env)이 없어도 앱을 만들 수 있어야 한다. 여기서 하지 않으면
        # create_app() 을 부르는 순간 항상 .env 를 요구하게 된다.
        resolved = settings or get_settings()
        configure(resolved.log_level)
        app.state.settings = resolved

        # 테스트는 풀을 미리 등록해 둔다. 그때는 여기서 새로 만들지 않는다.
        owns_pool = not hasattr(app.state, "pool")
        if owns_pool:
            app.state.pool = await create_pool(resolved)
        app.state.runner = ScanRunner(app.state.pool, resolved)
        # 중단된 스캔을 running 인 채로 두면 화면이 계속 스캔 중으로 표시한다.
        await ScanRepository(app.state.pool).mark_orphans_interrupted()
        # 수집은 여기서만 실행된다. 이것을 띄우지 않으면 접수는 되는데 아무도 옮기지
        # 않고, 항목이 queued 인 채로 영원히 남는다. 끊긴 전송의 회수는
        # 별도 정리 작업 없이 러너의 requeue_stale 이 첫 주기에 한다.
        #
        # **스토리지가 없으면 안 띄운다.** 옮길 곳이 없으니 집어 봐야 전부
        # storage_failed 가 되고, 그것은 대기 중이 아니라 실패로 기록되어
        # 되돌릴 수 없다. 접수도 같은 판단(require_storage)으로 막혀 있으므로
        # 큐가 늘지도 않는다. 기다리는 편이 옳다.
        app.state.collect_runner = CollectRunner(app.state.pool, resolved)
        if ObjectStore(resolved).is_configured():
            await app.state.collect_runner.start()
        else:
            _log.warning(
                "오브젝트 스토리지가 설정되지 않아 수집 워커를 띄우지 않는다. "
                "커넥션 관리와 스캔은 그대로 동작한다"
            )
        try:
            yield
        finally:
            # 풀을 닫기 전에 기다린다. 먼저 닫으면 실행 중이던 스캔의 다음
            # flush() 가 닫힌 풀에서 실패하고, 그 행은 running 인 채로 남는다.
            await app.state.runner.stop()
            await app.state.collect_runner.stop()
            if owns_pool:
                await app.state.pool.close()

    app = FastAPI(
        title="ARDP Connector",
        version="0.1.0",
        description=_DESCRIPTION,
        lifespan=lifespan,
    )

    app.middleware("http")(request_id_middleware)
    problem.install(app)
    app.include_router(health.router)
    app.include_router(connection_types.router)
    app.include_router(connections.router)
    app.include_router(scans.router)
    app.include_router(collections.router)
    return app
