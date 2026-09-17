"""HTTP 표면 — contracts/extractor-interface.md

    GET  /health            EX-IF-001  받을 수 있는가 + 여는 모듈
    POST /{module}/execute  EX-IF-002  202 로 받고, 워커가 처리한 뒤 callback_url 로 알린다
    GET  /openapi.json      EX-IF-003  FastAPI 가 만든다 — app-api 의 Swagger 탭

여기 «없는» 것: job_id · run_id · 상태 조회. 신원은 callback_url 과 output_uri 모양에 있다.
"""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
import traceback
import urllib.error
import urllib.request
from contextlib import asynccontextmanager
from importlib.resources import files
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from .extract import Job, failure_status_msg, process
from .settings import ExtractorSettings
from .storage import Storage
from .version import COMPONENT, COMPONENT_VERSION

log = logging.getLogger("extractor.service")

#: 여는 모듈 — `POST /{module}/execute` 의 경로. 등록 안 된 이름은 404.
MODULES = {"main": "원본 문서 1건 → 산출물 6종 (document.json 대표)"}

#: 콜백 재시도 간격 — 5xx · 무응답만. 4xx 는 멈춘다 (component-surface.md §4).
BACKOFF = (1.0, 5.0, 25.0)


class ExecuteBody(BaseModel):
    """§2.2 공통 본문. 모르는 필드는 무시한다 — 부르는 쪽이 필드를 늘려도 막히지 않게."""

    model_config = ConfigDict(extra="allow")

    input_uri: str
    output_uri: str
    callback_url: str
    parameters: dict[str, Any] = {}


def notify(url: str, body: dict, sleep=time.sleep) -> bool:
    """결과를 알린다. 2xx 면 끝, 4xx 면 멈춤, 5xx · 무응답은 짧게 재시도. 예외를 던지지 않는다."""
    if not url:
        log.info("callback_url 이 비었다 — 알리지 않는다 (%s)", body["status"])
        return False
    payload = json.dumps(body, ensure_ascii=False).encode()
    for wait in (0.0, *BACKOFF):
        if wait:
            sleep(wait)
        request = urllib.request.Request(url, payload, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                log.info("콜백 %d %s", response.status, response.read(200).decode(errors="replace"))
                return True
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                log.warning(
                    "콜백 거절 %d — 재시도하지 않는다: %s",
                    exc.code,
                    exc.read(300) if exc.fp else b"",
                )
                return False
            log.warning("콜백 %d — 재시도", exc.code)
        except Exception as exc:  # noqa: BLE001
            log.warning("콜백 실패 — 재시도: %s", exc)
    log.error("콜백을 포기한다 — 오케스트레이터 타임아웃 스윕이 되돌린다: %s", url)
    return False


class Worker:
    """CPU 를 오래 쓰는 동기 처리 — 스레드 하나, 유한 큐. 이벤트 루프를 막지 않는다."""

    def __init__(self, settings: ExtractorSettings, storage: Storage) -> None:
        self.settings = settings
        self.storage = storage
        self.queue: queue.Queue[Job | None] = queue.Queue(maxsize=settings.extractor_queue_max)
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, name="extract", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """진행 중인 한 건은 끝낸다 — 끊으면 부르는 쪽에는 연결 거부와 구분되지 않는다."""
        if self._thread:
            self.queue.put(None)
            self._thread.join(timeout=60)

    def _loop(self) -> None:
        while (job := self.queue.get()) is not None:
            notify(job.callback_url, self.run(job))

    def run(self, job: Job) -> dict:
        try:
            return process(job, self.storage, self.settings)
        except Exception as exc:  # noqa: BLE001 — 한 건이 워커를 죽이지 않는다
            log.error("실패 %s: %s\n%s", job.input_uri, exc, traceback.format_exc())
            return {
                "status": "FAILED",
                "status_msg": failure_status_msg(job, exc),
                "output_uri": None,
                "component_version": COMPONENT_VERSION,
            }


def create_app(settings: ExtractorSettings | None = None) -> FastAPI:
    config = settings or ExtractorSettings()
    storage = Storage(config)
    worker = Worker(config, storage)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        worker.start()
        yield
        worker.stop()

    app = FastAPI(
        title="ardp-extractor",
        version=COMPONENT_VERSION,
        description=(
            "문서 추출 — contracts/extractor-interface.md. **샘플 구현(stub)** 이다: "
            "텍스트 레이어만 읽고 그림 캡션은 ollama 로 만든다. 외주 이미지가 오면 교체한다."
        ),
        lifespan=lifespan,
    )
    app.state.worker = worker

    #: `GET /openapi.json` 은 FastAPI 자동 명세가 아니라 **정의서의 명세**를 낸다 (EX-IF-003).
    #: 자동 명세에는 콜백 · status_msg(문서관리 정보) · 오류 응답이 없다. 원본은
    #: scripts/build_spec.py 가 만든 src/openapi.json (= contracts/extractor-openapi.yaml).
    spec = json.loads(files(__package__).joinpath("openapi.json").read_text(encoding="utf-8"))
    app.openapi = lambda: spec

    @app.get("/health", tags=["system"])
    def health() -> Any:
        """EX-IF-001 — 받을 수 있는가. 큐가 차면 503."""
        body = {
            "status": "ok",
            "component": COMPONENT,
            "component_version": COMPONENT_VERSION,
            "runs": list(MODULES),
            "queue_depth": worker.queue.qsize(),
            "llm": {
                "url": config.ollama_url or None,
                "caption_model": config.ollama_model_caption if config.ollama_url else None,
            },
        }
        if worker.queue.full():
            return JSONResponse(status_code=503, content={**body, "status": "busy"})
        return body

    @app.post("/{module}/execute", status_code=202, tags=["execute"])
    def execute(module: str, body: ExecuteBody) -> Any:
        """EX-IF-002 — 202 는 «받았다». 결과는 callback_url 로."""
        if module not in MODULES:
            return _refuse(404, f"모르는 모듈: {module}", runs=list(MODULES))
        if not body.output_uri.endswith("/"):
            return _refuse(400, "output_uri 는 슬래시로 끝나는 프리픽스다")
        for key in ("input_uri", "output_uri"):
            if not storage.accepts(getattr(body, key)):
                return _refuse(400, f"{key} 는 s3:// 여야 한다: {getattr(body, key)!r}")
        job = Job(module, body.input_uri, body.output_uri, body.callback_url, body.parameters)
        try:
            worker.queue.put_nowait(job)
        except queue.Full:
            #: 백프레셔는 실패가 아니다 — 부르는 쪽은 재시도 횟수에 안 세고 다음 주기에 다시 낸다.
            return JSONResponse(
                status_code=429,
                content={"accepted": False, "error": "큐가 찼다"},
                headers={"Retry-After": "30"},
            )
        log.info("접수 /%s/execute %s → %s", module, body.input_uri, body.output_uri)
        return {"accepted": True, "component_version": COMPONENT_VERSION}

    return app


def _refuse(code: int, reason: str, **extra: Any) -> JSONResponse:
    return JSONResponse(status_code=code, content={"accepted": False, "error": reason, **extra})


def main() -> int:
    """`ardp-extractor` — 표면을 연다."""
    import uvicorn

    settings = ExtractorSettings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104 — 컨테이너 안이다
        port=settings.extractor_port,
        log_level=settings.log_level.lower(),
    )
    return 0


__all__ = ["MODULES", "ExecuteBody", "Worker", "create_app", "main", "notify"]
