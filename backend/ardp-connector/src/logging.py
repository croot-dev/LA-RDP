"""`connector` 로거의 JSON 한 줄 로그 형식과 요청별 request id 를 설정한다.

각 줄에는 `time`(UTC), `level`, `logger`, `message` 와 상황에 따라 `request_id`, `exception` 이
들어간다. request id 는 빠뜨리지 않도록 인자 대신 contextvar 로 전달한다.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from uuid import uuid4

from starlette.requests import Request
from starlette.responses import Response

#: 요청에 이 헤더가 있으면 그 값을 request id 로 쓴다. 새로 만들면 게이트웨이 로그와 연결할 수 없다.
REQUEST_ID_HEADER = "X-Request-Id"

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

#: JSON 핸들러를 설정할 로거 이름이다. 이 이름 아래의 로거만 바꾸고 다른 라이브러리의 로거
#: 형식은 바꾸지 않는다.
_ROOT = "connector"


def current_request_id() -> str | None:
    return _request_id.get()


class _JsonLines(logging.Formatter):
    """로그 레코드 하나를 JSON 한 줄로 만든다. 예외 스택트레이스도 문자열 필드로 넣는다.

    여러 줄로 기록하면 로그 수집기가 스택트레이스의 각 줄을 별개의 로그로 읽기 때문이다.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            # 시각을 직접 기록한다. 도커가 붙이는 시각은 로그를 파일이나 수집기로 옮기면 사라진다.
            # 컨테이너의 지역 시간대는 환경마다 달라 UTC 로 기록한다.
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = current_request_id()
        if request_id is not None:
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure(level: str) -> None:
    """`connector` 로거의 기존 핸들러를 모두 지우고 JSON 핸들러 하나를 등록한다.

    기존 핸들러를 먼저 지우므로 여러 번 호출해도 핸들러가 중복되지 않는다.
    """
    logger = logging.getLogger(_ROOT)
    logger.setLevel(level.upper())
    logger.handlers.clear()

    handler = logging.StreamHandler()
    handler.setFormatter(_JsonLines())
    logger.addHandler(handler)
    # 루트 로거로 전파하지 않는다. 전파하면 uvicorn 의 핸들러가 같은 로그를 한 번 더 기록한다.
    logger.propagate = False


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """요청 헤더의 request id 를 쓰거나 새로 만들어 contextvar 와 응답 헤더에 넣는다.

    응답 헤더로 돌려주지 않으면 화면이 요청과 로그 줄을 연결할 수 없다.
    """
    request_id = request.headers.get(REQUEST_ID_HEADER) or uuid4().hex
    token = _request_id.set(request_id)
    try:
        response = await call_next(request)
    finally:
        _request_id.reset(token)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response
