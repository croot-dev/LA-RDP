"""RFC 9457 형식의 오류 응답(application/problem+json).

code 를 따로 두는 이유: 화면이 사람 읽을 문장을 파싱해 분기하면 문구를 고치는
순간 깨진다.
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
        """**요청이 틀린 것도 이 API 의 계약이다.**

        이것이 없으면 FastAPI 기본 처리기가 `code` 없는 다른 형식으로 답해서,
        화면이 오류 종류를 응답 형식으로 구분하게 된다.

        `errors` 는 싣고 `input` 은 뺀다. pydantic 의 `missing` 오류는 그 자리에
        **본문 전체**를 담아서, 비밀번호를 입력한 폼에서 필수 항목 하나를 빠뜨리면
        그 비밀번호가 평문으로 돌아간다. `loc` 만으로도 어느 필드인지 알 수 있다.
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

    #: 프레임워크가 라우팅 단계에서 내는 것들. 상태 코드마다 안정적인 `code` 를 준다.
    _ROUTING_CODES = {404: "not_found", 405: "method_not_allowed"}

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http(_request: Request, exc: Exception) -> JSONResponse:
        """라우팅 단계의 오류도 같은 모양으로 내보냅니다.

        경로가 없거나 메서드가 안 맞으면 Starlette 이 자기 처리기로 답합니다.
        그 응답은 `{"detail": "Not Found"}` 여서 `code` 가 없습니다. 화면은 `code`
        로 분기하도록 만들어져 있으므로, 오타 난 URL 하나 때문에 처리 못 하는
        응답을 받게 됩니다.

        `api.md` 는 오류가 RFC 9457 형식으로 나간다고 조건 없이 적어 두었습니다.
        그 약속을 지키는 자리입니다.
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
        """예상 못 한 예외도 problem+json 으로 나갑니다.

        위 둘(`ConnectorError`, `RequestValidationError`)이 못 잡는 예외는
        여기로 옵니다. 없으면 Starlette 기본 처리기가 받아 맨 500(problem+json
        이 아닌)을 내고, 화면이 `code` 로 분기하도록 만들어 놓은 계약이 가장
        다급한 순간에 깨집니다.

        `detail` 에는 예외 메시지를 싣지 않습니다. 내부 사정이 그대로 응답에
        나가면 안 되기 때문입니다. 대신 로그에 `exception` 수준으로 남기며,
        request id 는 로깅 미들웨어가 자동으로 붙입니다.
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
