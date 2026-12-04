"""모든 오류를 RFC 9457 형식(application/problem+json)으로 응답하는 예외 처리기를 등록한다.

`code` 를 따로 두는 이유는 화면이 `detail` 문장으로 분기하면 문구를 고칠 때 화면이 깨지기 때문이다.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.errors import ConnectorError

_log = logging.getLogger("connector.api")

_TITLES = {
    "duplicate_name": "Connection name already exists",
    "unknown_type": "Unknown connection type",
    "invalid_config": "Invalid connection config",
    "not_found": "Not found",
    "invalid_query": "Invalid query parameter",
    "unknown_field_name": "Unknown field name",
    "option_lookup_failed": "Option lookup failed",
    "scan_already_running": "Scan already running",
    "scan_not_cancellable": "Scan is not cancellable",
    "scan_target_unreadable": "Scan target unreadable",
    "scan_source_lost": "Scan source lost",
    "invalid_execute_request": "Invalid execute request",
    "unknown_job_connection": "Unknown job connection",
    "job_connection_unavailable": "Job connection lookup unavailable",
    "storage_not_configured": "Object storage is not configured",
    "invalid_request": "Invalid request",
    "internal_error": "Internal server error",
    "method_not_allowed": "Method not allowed",
    "http_error": "Request could not be handled",
}


def install(app: FastAPI) -> None:
    @app.exception_handler(ConnectorError)
    async def _handle(_request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, ConnectorError)
        return JSONResponse(
            status_code=exc.status,
            media_type="application/problem+json",
            content={
                "type": f"/errors/{exc.code.replace('_', '-')}",
                "title": _TITLES.get(exc.code, "Connector error"),
                "status": exc.status,
                "detail": exc.detail,
                "code": exc.code,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_request: Request, exc: Exception) -> JSONResponse:
        """요청 검증 오류를 problem+json 형식의 422 응답으로 바꾼다.

        `errors` 에서 `input` 을 뺀다. pydantic 의 `missing` 오류는 요청 본문 전체를 `input` 에 넣어
        비밀번호가 응답에 평문으로 포함되기 때문이다.
        """
        assert isinstance(exc, RequestValidationError)
        return JSONResponse(
            status_code=422,
            media_type="application/problem+json",
            content={
                "type": "/errors/invalid-request",
                "title": _TITLES["invalid_request"],
                "status": 422,
                "detail": "요청 본문이나 경로 값이 규격과 맞지 않는다",
                "code": "invalid_request",
                "errors": [
                    {key: value for key, value in item.items() if key != "input"}
                    for item in jsonable_encoder(exc.errors())
                ],
            },
        )

    #: Starlette 이 라우팅 단계에서 내는 오류의 상태 코드별 `code` 다.
    _ROUTING_CODES = {404: "not_found", 405: "method_not_allowed"}

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(_request: Request, exc: Exception) -> JSONResponse:
        """없는 경로나 맞지 않는 메서드 같은 라우팅 오류도 problem+json 으로 응답한다.

        Starlette 기본 응답(`{"detail": "Not Found"}`)에는 `code` 가 없어, `code` 로 분기하는 화면이
        처리할 수 없기 때문이다.
        """
        assert isinstance(exc, StarletteHTTPException)
        code = _ROUTING_CODES.get(exc.status_code, "http_error")
        return JSONResponse(
            status_code=exc.status_code,
            media_type="application/problem+json",
            content={
                "type": f"/errors/{code.replace('_', '-')}",
                "title": _TITLES[code],
                "status": exc.status_code,
                "detail": str(exc.detail),
                "code": code,
            },
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
        """다른 처리기가 잡지 않은 예외를 problem+json 형식의 500 으로 응답한다.

        내부 정보가 노출되지 않도록 예외 메시지는 `detail` 에 넣지 않고 로그에만 남긴다.
        """
        _log.exception("처리하지 못한 예외", exc_info=exc)
        return JSONResponse(
            status_code=500,
            media_type="application/problem+json",
            content={
                "type": "/errors/internal-error",
                "title": _TITLES["internal_error"],
                "status": 500,
                "detail": "서버에서 처리하지 못했다",
                "code": "internal_error",
            },
        )
