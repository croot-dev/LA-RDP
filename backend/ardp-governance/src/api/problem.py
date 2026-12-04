"""RFC 9457 형식의 오류 응답(application/problem+json).

`code` 를 따로 두는 이유는 화면이 문구를 파싱해 분기하면 문구 수정 시 깨지기 때문.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..errors import GovernanceError

_TITLES = {
    "deletion_conflict": "Referenced item cannot be deleted",
    "not_found": "Not found",
    "duplicate_term": "Term name already exists in this domain",
    "duplicate_expression": "Expression already exists for this term",
    "unknown_code": "Unknown code value",
    "invalid_status": "Invalid status transition",
    "invalid_query": "Invalid query parameter",
    "invalid_request": "Invalid request",
}


def install(app: FastAPI) -> None:
    """`GovernanceError` 와 요청 검증 실패를 problem+json 으로 변환하는 핸들러 등록.

    `HTTPException`(GD 그룹 · GD 표 API)은 FastAPI 기본 형식 그대로 응답.
    """

    @app.exception_handler(GovernanceError)
    async def _handle(_request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, GovernanceError)
        return JSONResponse(
            status_code=exc.status,
            media_type="application/problem+json",
            content={
                "type": f"/errors/{exc.code.replace('_', '-')}",
                "title": _TITLES.get(exc.code, "Governance error"),
                "status": exc.status,
                "detail": exc.detail,
                "code": exc.code,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation(_request: Request, exc: Exception) -> JSONResponse:
        """요청 검증 실패를 같은 problem+json 형식(422)으로 변환.

        FastAPI 기본 형식을 쓰면 화면이 오류 형식 두 벌을 다뤄야 하기 때문.
        """
        assert isinstance(exc, RequestValidationError)
        return JSONResponse(
            status_code=422,
            media_type="application/problem+json",
            content={
                "type": "/errors/invalid-request",
                "title": _TITLES["invalid_request"],
                "status": 422,
                "detail": "요청 본문이나 파라미터가 규격과 다르다",
                "code": "invalid_request",
                "errors": [
                    {"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]}
                    for e in exc.errors()
                ],
            },
        )
