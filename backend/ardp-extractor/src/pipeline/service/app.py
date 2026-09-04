"""HTTP 표면 — 2개뿐 (`contracts/interface.md` §2.1 · §2.2)

    GET  /health          `EX-IF-001`   받을 수 있는가 + 여는 모듈 목록
    POST /{run}/execute   `EX-IF-002`   받아서 202. 끝나면 callback_url 로 알림

── `{run}` 이 무엇인가 ─────────────────────────────────────────────
- **이 컴포넌트가 외부 호출용으로 «여는» 독립 모듈의 이름**
- 전체 실행일 수도, 일부만 돌리는 것일 수도 있음
- 지금 여는 것은 `main` 하나 (`MODULES`)
- **등록 안 된 이름은 404.** 조용히 전체 실행으로 돌려 주지 않음 —
  부르는 쪽 표가 틀렸다는 사실이 영영 안 드러남

── 여기 «없는» 것이 계약의 절반 ────────────────────────────────────
`job_id` · `run_id` · `component_id` · 상태 조회 · 작업번호 발급.
이 컨테이너는 자기가 어느 Job 의 몇 번째 시도인지 모르고, 알 필요도 없음.

── 이 파일이 얇은 이유 ─────────────────────────────────────────────
파이프라인 본체(`src/pipeline/**`)는 받은 것이고 한 줄도 안 고침.
여기 있는 것은 HTTP 를 큐 넣기로 옮기는 일뿐.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from .runner import MODULES, Full, Job, Runner
from .settings import ServiceSettings
from .version import COMPONENT, component_version

log = logging.getLogger("pipeline.service")

#: 부르는 쪽이 스토리지 «제품»을 감춰 줌. 우리는 HTTP 만 앎.
ALLOWED_SCHEMES = ("http", "https")


class ExecuteBody(BaseModel):
    """§2.2 의 요청 본문.

    모르는 필드는 통과 — 부르는 쪽이 필드를 늘렸다고 422 를 내면
    그쪽 배포가 우리에게 막힘.
    """

    model_config = ConfigDict(extra="allow")

    input_uri: str
    output_uri: str
    callback_url: str
    parameters: dict = {}


def create_app(settings: ServiceSettings | None = None) -> FastAPI:
    config = settings or ServiceSettings()
    runner = Runner(
        concurrency=config.extractor_concurrency, queue_max=config.extractor_queue_max
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        runner.start()
        yield
        #: **진행 중인 응답은 끝낸다** (interface.md §2.1). 끊으면 부르는 쪽에는
        #: 연결 거부와 구분되지 않는다.
        runner.stop()

    app = FastAPI(title=COMPONENT, version=component_version(), lifespan=lifespan)

    @app.get("/health", tags=["system"])
    def health() -> Any:
        """「받을 수 있는가」에 답함 — 「잘 지내는가」가 아님.

        - 큐가 찼으면 503. 200 을 주면 부르는 쪽이 계속 보내고 전부 429 로 되돌아옴
        - `runs` 는 계약에 없는 «선택» 필드. 부르는 쪽이 「표가 가리키는 모듈을
          실제로 여는가」를 배포 «전»에 확인할 수 있게 함
        """
        body = {
            "status": "ok",
            "component": COMPONENT,
            "component_version": component_version(),
            "queue_depth": runner.depth,
            "runs": list(MODULES),
        }
        if not runner.accepting:
            return JSONResponse(status_code=503, content={**body, "status": "starting"})
        return body

    @app.post("/{run}/execute", status_code=202, tags=["execute"])
    def execute(run: str, body: ExecuteBody) -> Any:
        """받았다고만 답함. 처리는 워커 담당.

        여기서 기다리면 부르는 쪽 실행 슬롯이 1분~1시간 묶임 —
        제출과 완료를 나눈 이유가 그것.
        """
        if run not in MODULES:
            #: **모르는 모듈은 404.** 부르는 쪽 표가 없는 모듈을 가리키는 중이고,
            #: 조용히 `main` 으로 돌려 주면 그 사실이 영영 안 드러남.
            return _refuse(
                404, f"«{run}» 은 이 컴포넌트가 여는 모듈이 아니다", {"runs": list(MODULES)}
            )

        for name, value in (("input_uri", body.input_uri), ("output_uri", body.output_uri)):
            if urlparse(value).scheme not in ALLOWED_SCHEMES:
                #: `s3://` 를 받기 시작하면 그때부터 SDK 와 자격증명이 필요해짐.
                #: 계약이 «조용히» 넓어지는 것을 여기서 차단.
                return _refuse(400, f"{name} 은 http(s) 여야 한다: {value!r}")
        if not body.output_uri.endswith("/"):
            #: 프리픽스. 파일 1개로 오해하면 산출물이 한 장만 남음.
            return _refuse(400, f"output_uri 는 프리픽스다 — 슬래시로 끝나야 한다: {body.output_uri!r}")
        if urlparse(body.callback_url).scheme not in ALLOWED_SCHEMES:
            return _refuse(400, "callback_url 이 없거나 http(s) 가 아니다")

        try:
            runner.submit(
                Job(
                    run=run,
                    input_uri=body.input_uri,
                    output_uri=body.output_uri,
                    callback_url=body.callback_url,
                    parameters=body.parameters,
                )
            )
        except Full:
            #: **백프레셔는 실패가 아님.** 부르는 쪽은 재시도 횟수에 안 세고
            #: 다음 주기에 다시 냄.
            return JSONResponse(
                status_code=429,
                content={"accepted": False, "error": "지금은 받을 수 없다"},
                headers={"Retry-After": "30"},
            )

        return {"accepted": True, "component_version": component_version()}

    return app


def _refuse(code: int, reason: str, extra: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=code, content={"accepted": False, "error": reason, **(extra or {})}
    )


__all__ = ["ALLOWED_SCHEMES", "MODULES", "ExecuteBody", "create_app"]
