"""FastAPI 앱을 만들고 라우터, 예외 처리기, 수명 주기를 연결한다.

의존성 조립은 이 모듈에서만 한다.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api import connection_types, connections, execute, health, problem, scans
from src.api.deps import storage_ready
from src.config import Settings, get_settings
from src.db import create_pool
from src.logging import configure, request_id_middleware
from src.repositories.scans import ScanRepository
from src.services.collect import CollectRunner
from src.services.scans import ScanRunner

_log = logging.getLogger("connector.api")

#: Swagger 첫 화면에 그대로 표시되는 API 설명이다. 읽는 사람은 화면 개발자이므로 내부 설계
#: 용어가 아니라 이 API 로 무엇을 할 수 있는지를 적는다.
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

오케스트레이터가 `POST /main/execute` 로 항목 1건씩 요청하면 워커가 원천에서
읽어 오브젝트 스토리지에 올리고, 끝나면 접수할 때 받은 `callback_url` 로 결과를
1번 보냅니다. 화면이 직접 부르는 API 가 아닙니다.

**오브젝트 스토리지 설정이 없으면 `/main/execute` 만 503 입니다.** 커넥션
관리와 스캔은 그대로 동작합니다.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # 설정은 `create_app()` 이 아니라 lifespan 에서 읽는다. `create_app()` 에서 읽으면 `.env`
        # 없이는 앱 객체를 만들 수 없어, OpenAPI 생성처럼 설정이 필요 없는 작업도 실패하기 때문이다.
        resolved = settings or get_settings()
        configure(resolved.log_level)
        app.state.settings = resolved

        # 테스트가 풀을 미리 등록했으면 새로 만들지 않는다.
        owns_pool = not hasattr(app.state, "pool")
        if owns_pool:
            app.state.pool = await create_pool(resolved)
        app.state.runner = ScanRunner(app.state.pool, resolved)
        # 이전 프로세스가 끝내지 못한 queued·running 스캔을 interrupted 로 바꾼다. running 으로 두면
        # 화면이 계속 스캔 중으로 표시하기 때문이다.
        await ScanRepository(app.state.pool).mark_orphans_interrupted()
        # 수집 워커는 여기서만 시작한다. 시작하지 않으면 접수된 run 이 queued 로 계속 남는다. 이전
        # 프로세스에서 끊긴 전송은 워커가 첫 주기에 `requeue_stale` 로 대기 상태로 되돌린다.
        # 스토리지 설정이 없으면 수집 워커를 시작하지 않는다. 시작하면 선점한 run 이 모두
        # storage_failed 로 확정되기 때문이다. 접수도 `require_storage` 로 거절해 대기 run 이 쌓이지
        # 않는다.
        app.state.collect_runner = CollectRunner(app.state.pool, resolved)
        if storage_ready(resolved):
            await app.state.collect_runner.start()
        else:
            _log.warning(
                "오브젝트 스토리지가 설정되지 않아 수집 워커를 띄우지 않는다. "
                "커넥션 관리와 스캔은 그대로 동작한다"
            )
        try:
            yield
        finally:
            # DB 풀을 닫기 전에 스캔 종료를 기다린다. 먼저 닫으면 실행 중인 스캔의 다음 `flush()` 가
            # 실패해 그 스캔이 running 으로 남기 때문이다.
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
    app.include_router(execute.router)
    return app
