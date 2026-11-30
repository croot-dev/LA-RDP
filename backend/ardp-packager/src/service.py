"""패키저 HTTP 서비스(:8104). `contracts/interface.md`에 정의한 컨테이너 API를 구현한다.

    GET  /health               200 {status, component, component_version, runs}
    POST /bundling/execute     202 → 봉인 후 callback_url로 결과 전송
    POST /publishing/execute   202 → 목적지 FTP로 전송 후 callback_url로 결과 전송

202는 요청을 받았다는 뜻이고, 실제 작업은 응답 뒤에 실행한다.

요청 한 건을 따라가는 순서:
    봉인  bundling() → _run_bundling() → _seal_and_report() → bundling.workflow.seal()
    발행  publishing() → _publish_and_report() → publishing.workflow.publish()
    결과  두 경로 모두 callbacks.send_callback()으로 보낸다
"""

from __future__ import annotations

import json
import logging
import threading
from typing import Any

from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .bundling.workflow import Source, Superseded, Target, callback_status, error_code_of, seal
from .callbacks import send_callback
from .db import Database
from .logs import configure, fields, run_context
from .publishing.ftp import FtpUploader
from .publishing.workflow import PublishFailed, publish, publish_status
from .settings import PackagerSettings
from .storage import S3Storage, Storage

VERSION = "0.2.0"
COMPONENT = "ardp-packager"
RUNS = ("bundling", "publishing")
log = logging.getLogger(COMPONENT)
#: run_id → 진행 중인 봉인의 중단 신호. 스윕이 같은 run을 다시 보내면 이전 봉인을 멈추고
#: 새 시도만 결과를 쓴다. 두 봉인이 같은 키를 덮어쓰면 tar와 메타 파일이 어긋나기 때문이다.
_running: dict[str, threading.Event] = {}
_running_lock = threading.Lock()
#: 목적지 전송 구현. 테스트에서 Fake로 교체한다.
_connect = FtpUploader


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
    """패키저의 HTTP 앱을 생성한다. 테스트에서는 저장소와 조회 구현을 인자로 지정할 수 있다."""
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
        tasks.add_task(_run_bundling, store, rows, target, request)
        return _accepted()

    @app.post("/publishing/execute", status_code=202)
    def publishing(request: ExecuteIn, tasks: BackgroundTasks) -> JSONResponse:
        """봉인된 tar.gz 를 목적지 FTP 로 보냅니다.

        `parameters.job_connection_id` 가 가리키는 목적지 복사본으로 접속합니다. 같은 이름의 파일이
        있으면 덮어씁니다. 결과는 `callback_url` 로 한 번 보냅니다.
        """
        tasks.add_task(_publish_and_report, store, rows, request)
        return _accepted()

    return app


def _accepted() -> JSONResponse:
    return JSONResponse(status_code=202, content={"accepted": True, "component_version": VERSION})


def _run_bundling(store: Storage, source: Source, target: Target, request: ExecuteIn) -> None:
    """같은 run의 이전 봉인에 중단을 알리고 이 시도를 등록한 뒤 봉인한다. 백그라운드 작업이다."""
    cancel = threading.Event()
    with _running_lock:
        previous = _running.get(target.run_id)
        if previous is not None:
            previous.set()
        _running[target.run_id] = cancel
    try:
        with run_context(job_id=target.job_id, run_id=target.run_id):
            _seal_and_report(store, source, target, request, cancel)
    finally:
        with _running_lock:
            # 자기 신호일 때만 지운다. 그사이 새 시도가 등록했다면 그 신호를 지우는 순간
            # 그다음 시도가 새 시도를 멈출 수 없게 된다.
            if _running.get(target.run_id) is cancel:
                del _running[target.run_id]


def _seal_and_report(
    store: Storage, source: Source, target: Target, request: ExecuteIn, cancel: threading.Event
) -> None:
    """봉인하고 결과를 콜백으로 보낸다. 새 시도에 밀려 멈춘 봉인은 콜백을 보내지 않는다."""
    try:
        sealed = seal(
            target,
            source,
            store,
            version=VERSION,
            cancelled=cancel.is_set,
            include_raw=request.parameters.get("include_raw") is True,
        )
    except Superseded:
        log.info("봉인 중단: 같은 run의 새 시도가 들어왔다")
        return
    except Exception as exc:  # noqa: BLE001  어떤 오류든 실패 콜백으로 알린다
        if cancel.is_set():
            # 새 시도가 이 업로드를 정리하면서 난 오류다. 결과는 새 시도가 보낸다.
            log.info("봉인 중단: 같은 run의 새 시도가 들어왔다")
            return
        code = error_code_of(exc)
        log.exception("봉인 실패", extra=fields(error_code=code))
        message = f"봉인 실패: {type(exc).__name__}: {exc}"
        send_callback(request.callback_url, _failed(code, message))
        return
    log.info("봉인 완료", extra=fields(documents=sealed.documents))
    send_callback(request.callback_url, _completed(callback_status(sealed, target), sealed.tar_uri))


def _publish_and_report(store: Storage, source: Any, request: ExecuteIn) -> None:
    """tar.gz와 `.sha256`을 목적지로 보내고 결과를 콜백으로 보낸다.

    로그의 `job_id` · `run_id`는 발행 run의 `output_uri`에서 읽는다. `input_uri`의 경로에는
    이전 봉인 run의 ID가 들어 있기 때문이다. 읽을 수 없으면 식별자 없이 진행한다.
    """
    with run_context(**_run_ids(request.output_uri)):
        _publish(store, source, request)


def _run_ids(output_uri: str) -> dict[str, Any]:
    try:
        target = Target.of(output_uri)
    except ValueError:
        return {}
    return {"job_id": target.job_id, "run_id": target.run_id}


def _publish(store: Storage, source: Any, request: ExecuteIn) -> None:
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
        log.error("발행 실패", extra=fields(error_code=exc.code, error=str(exc)))
        send_callback(request.callback_url, _failed(exc.code, str(exc)))
        return
    except Exception as exc:  # noqa: BLE001  어떤 오류든 실패 콜백으로 알린다
        log.exception("발행 실패", extra=fields(error_code="publish_failed"))
        message = f"발행 실패: {type(exc).__name__}: {exc}"
        send_callback(request.callback_url, _failed("publish_failed", message))
        return
    log.info("발행 완료", extra=fields(destination=published.record["destination"]))
    send_callback(request.callback_url, _completed(publish_status(published), published.record_uri))


def _completed(status_msg: str, output_uri: str) -> dict[str, Any]:
    """성공 콜백. `status_msg`는 각 업무가 만든 LINEAGE_INFO JSON 문자열이다."""
    return {
        "status": "COMPLETED",
        "status_msg": status_msg,
        "output_uri": output_uri,
        "component_version": VERSION,
    }


def _failed(code: str, message: str) -> dict[str, Any]:
    """실패 콜백. `status_msg`는 커넥터 · governance와 같은 `{error_code, error}` JSON 이다."""
    return {
        "status": "FAILED",
        "status_msg": json.dumps({"error_code": code, "error": message}, ensure_ascii=False),
        "output_uri": None,
        "component_version": VERSION,
    }


def main() -> None:
    """`ardp-packager` 명령. 포트와 로그 레벨은 `.env`에서 읽는다.

    로그 설정은 앱을 만들기 전에 한 번만 적용하고 Uvicorn에는 `log_config=None`을 넘긴다.
    Uvicorn이 자기 설정을 다시 적용하면 접근 로그의 형식이 기본값으로 돌아가기 때문이다.
    """
    import uvicorn

    settings = PackagerSettings()
    configure(settings.log_level)
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104
        port=settings.packager_port,
        log_config=None,
        log_level=settings.log_level.lower(),
    )


__all__ = ["COMPONENT", "VERSION", "create_app", "main"]
