"""패키저 HTTP 서비스 (:8104). interface.md §2.2 의 컨테이너 쪽 API 다.

    GET  /health               200 {status, component, component_version, runs}
    POST /bundling/execute     202 → 봉인 후 callback_url 로 결과 전송
    POST /publishing/execute   202 → 목적지 FTP 로 전송 후 callback_url 로 결과 전송

202 는 요청을 받았다는 뜻이고, 실제 작업은 응답 뒤에 실행한다.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any

import httpx
from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .archive import SizeMismatch
from .db import Database, JobNotFound
from .ftp import FtpUploader
from .pack import (
    MissingDocId,
    MissingOutput,
    NothingToPack,
    Source,
    Superseded,
    Target,
    UnknownRun,
    callback_status,
    seal,
)
from .publish import PublishFailed, publish, publish_status
from .settings import PackagerSettings
from .storage import S3Storage, Storage

VERSION = "0.2.0"
COMPONENT = "ardp-packager"
RUNS = ("bundling", "publishing")
#: 콜백 전송 시도 횟수. 연결 오류와 5xx 만 다시 시도한다 (component-surface.md §4).
CALLBACK_ATTEMPTS = 3
log = logging.getLogger(COMPONENT)
_sleep = time.sleep
#: run_id → 진행 중인 봉인의 중단 신호. 스윕이 같은 run 을 다시 보내면 이전 봉인을 멈추고
#: 새 시도만 결과를 쓴다. 두 봉인이 같은 키를 덮어쓰면 tar 와 메타 파일이 어긋나기 때문이다.
_running: dict[str, threading.Event] = {}
_running_lock = threading.Lock()
#: 목적지 전송 구현. 테스트에서 Fake 로 교체한다.
_connect = FtpUploader
#: 봉인 실패 콜백의 `error_code`. 여기 없는 예외는 `seal_failed` 다.
_SEAL_ERROR_CODES: dict[type[Exception], str] = {
    NothingToPack: "nothing_to_pack",
    MissingOutput: "missing_output",
    MissingDocId: "missing_doc_id",
    UnknownRun: "unknown_run",
    SizeMismatch: "size_mismatch",
    JobNotFound: "job_not_found",
}


class ExecuteIn(BaseModel):
    input_uri: str
    output_uri: str = Field(description="run 프리픽스입니다. 슬래시로 끝납니다")
    callback_url: str
    parameters: dict[str, Any] = Field(default_factory=dict)


def create_app(
    settings: PackagerSettings | None = None,
    *,
    storage: Storage | None = None,
    source: Source | None = None,
) -> FastAPI:
    config = settings or PackagerSettings()
    store = storage or S3Storage(
        endpoint=config.s3_endpoint,
        access_key=config.s3_access_key,
        secret_key=config.s3_secret_key,
        region=config.s3_region,
    )
    rows = source or Database(config.pg_dsn)
    app = FastAPI(title=COMPONENT, version=VERSION, summary="팩 봉인(bundling) · 발행(publishing)")

    @app.get("/health")
    async def health() -> dict[str, Any]:
        """요청을 받을 수 있으면 200 을 반환합니다."""
        return {
            "status": "ok",
            "component": COMPONENT,
            "component_version": VERSION,
            "runs": list(RUNS),
        }

    @app.post("/bundling/execute", status_code=202)
    def bundling(request: ExecuteIn, tasks: BackgroundTasks) -> JSONResponse:
        """Job 의 산출물을 tar.gz 로 봉인합니다.

        `parameters.include_raw` 가 `true` 일 때만 수집 원본을 `data/raw` 에 넣습니다.
        `output_uri` 가 run 프리픽스(`s3://…/job/{job}/{component}/{run}/`)가 아니면 422 를
        반환합니다. 결과는 `callback_url` 로 한 번 보냅니다.
        """
        try:
            target = Target.of(request.output_uri)
        except ValueError as exc:
            return JSONResponse(status_code=422, content={"accepted": False, "error": str(exc)})
        tasks.add_task(_bundle, store, rows, target, request)
        return JSONResponse(
            status_code=202, content={"accepted": True, "component_version": VERSION}
        )

    @app.post("/publishing/execute", status_code=202)
    def publishing(request: ExecuteIn, tasks: BackgroundTasks) -> JSONResponse:
        """봉인된 tar.gz 를 목적지 FTP 로 보냅니다.

        `parameters.job_connection_id` 가 가리키는 목적지 복사본으로 접속합니다. 같은 이름의 파일이
        있으면 덮어씁니다. 결과는 `callback_url` 로 한 번 보냅니다.
        """
        tasks.add_task(_publish, store, rows, request)
        return JSONResponse(
            status_code=202, content={"accepted": True, "component_version": VERSION}
        )

    return app


def _bundle(store: Storage, source: Source, target: Target, request: ExecuteIn) -> None:
    token = threading.Event()
    with _running_lock:
        previous = _running.get(target.run_id)
        if previous is not None:
            previous.set()
        _running[target.run_id] = token
    try:
        _seal_and_call_back(store, source, target, request, token)
    finally:
        with _running_lock:
            if _running.get(target.run_id) is token:
                del _running[target.run_id]


def _seal_and_call_back(
    store: Storage, source: Source, target: Target, request: ExecuteIn, token: threading.Event
) -> None:
    try:
        sealed = seal(
            target,
            source,
            store,
            version=VERSION,
            cancelled=token.is_set,
            include_raw=request.parameters.get("include_raw") is True,
        )
    except Superseded:
        log.info("봉인 중단 %s: 같은 run 의 새 시도가 들어왔다", target.prefix)
        return
    except Exception as exc:  # noqa: BLE001  어떤 오류든 실패 콜백으로 알린다
        if token.is_set():
            # 새 시도가 이 업로드를 정리하면서 난 오류다. 결과는 새 시도가 보낸다.
            log.info("봉인 중단 %s: 같은 run 의 새 시도가 들어왔다", target.prefix)
            return
        log.exception("봉인 실패 %s", target.prefix)
        code = _SEAL_ERROR_CODES.get(type(exc), "seal_failed")
        _callback(request.callback_url, _failed(code, f"봉인 실패: {type(exc).__name__}: {exc}"))
        return
    log.info("봉인 %s 문서 %d건 → %s", target.prefix, sealed.documents, sealed.tar_uri)
    _callback(
        request.callback_url,
        {
            "status": "COMPLETED",
            "status_msg": callback_status(sealed, target),
            "output_uri": sealed.tar_uri,
            "component_version": VERSION,
        },
    )


def _publish(store: Storage, source: Any, request: ExecuteIn) -> None:
    """tar.gz 와 `.sha256` 을 목적지로 보낸다 (발행 설계서 §4)."""
    try:
        published = publish(
            request.input_uri,
            request.output_uri,
            request.parameters,
            source,
            store,
            connect=_connect,
            version=VERSION,
        )
    except PublishFailed as exc:
        log.warning("발행 실패 %s: %s", request.input_uri, exc)
        _callback(request.callback_url, _failed(exc.code, str(exc)))
        return
    except Exception as exc:  # noqa: BLE001  어떤 오류든 실패 콜백으로 알린다
        log.exception("발행 실패 %s", request.input_uri)
        message = f"발행 실패: {type(exc).__name__}: {exc}"
        _callback(request.callback_url, _failed("publish_failed", message))
        return
    log.info("발행 %s → %s", request.input_uri, published.record["destination"])
    _callback(
        request.callback_url,
        {
            "status": "COMPLETED",
            "status_msg": publish_status(published),
            "output_uri": published.record_uri,
            "component_version": VERSION,
        },
    )


def _failed(code: str, message: str) -> dict[str, Any]:
    """실패 콜백. `status_msg` 는 커넥터 · governance 와 같은 `{error_code, error}` JSON 이다."""
    return {
        "status": "FAILED",
        "status_msg": json.dumps({"error_code": code, "error": message}, ensure_ascii=False),
        "output_uri": None,
        "component_version": VERSION,
    }


def _callback(url: str, body: dict[str, Any]) -> None:
    """결과를 콜백으로 보낸다. 연결 오류와 5xx 는 다시 시도하고 4xx 는 바로 멈춘다."""
    for attempt in range(1, CALLBACK_ATTEMPTS + 1):
        try:
            response = httpx.post(url, json=body, timeout=30)
        except httpx.InvalidURL as exc:
            log.error("콜백 주소가 잘못되었다 %s: %s", url, exc)
            return
        except httpx.HTTPError as exc:
            log.warning("콜백 연결 실패 %s (%d/%d): %s", url, attempt, CALLBACK_ATTEMPTS, exc)
        else:
            if response.status_code < 500:
                log.info("콜백 %s %s", response.status_code, url)
                return
            log.warning("콜백 %s (%d/%d) %s", response.status_code, attempt, CALLBACK_ATTEMPTS, url)
        if attempt < CALLBACK_ATTEMPTS:
            _sleep(2**attempt)
    log.error("콜백 전송을 포기했다 %s", url)


def main() -> None:
    """`ardp-packager` 명령. 포트는 `.env` 에서 읽는다."""
    import uvicorn

    settings = PackagerSettings()
    logging.basicConfig(level=settings.log_level.upper())
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104
        port=settings.packager_port,
        log_level=settings.log_level.lower(),
    )


__all__ = ["COMPONENT", "VERSION", "create_app", "main"]
