"""로그의 «형식»과 «맥락»을 한 곳에서 정한다.

형식이 갈리면 모아 놓고 못 읽는다. 그래서 한 줄 = 한 JSON 객체다 —
사람이 보기엔 답답하지만, 이 로그를 읽는 것은 대개 사람이 아니라 수집기다.

**request id 를 인자로 들고 다니지 않는다.** 함수 서명마다 그것을 끼우면
언젠가 한 곳에서 빠뜨리고, 빠뜨린 그 줄이 하필 우리가 찾는 줄이다.
contextvar 는 「같은 요청을 처리하는 동안」을 따라다닌다.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from uuid import uuid4

from starlette.requests import Request
from starlette.responses import Response

#: 게이트웨이가 붙였으면 그것을 쓴다 — 우리가 갈아치우면 두 로그를 못 잇는다.
REQUEST_ID_HEADER = "X-Request-Id"

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

#: 이 이름 «아래»에만 붙인다. 남의 라이브러리 로거를 우리 형식으로 바꾸지 않는다 —
#: 그것은 그쪽의 형식이고 우리가 정할 자리가 아니다.
_ROOT = "connector"


def current_request_id() -> str | None:
    return _request_id.get()


class _JsonLines(logging.Formatter):
    """한 줄 = 한 사건. 예외도 그 안에 «문자열로» 넣는다.

    여러 줄로 뱉으면 수집기가 그것을 여러 사건으로 읽고,
    스택트레이스의 가운데 줄만 검색에 걸리는 일이 생긴다.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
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
    """**한 번만** 부른다 (lifespan). 두 번 부르면 핸들러가 겹쳐 두 줄씩 찍힌다."""
    logger = logging.getLogger(_ROOT)
    logger.setLevel(level.upper())
    logger.handlers.clear()

    handler = logging.StreamHandler()
    handler.setFormatter(_JsonLines())
    logger.addHandler(handler)
    # 루트로 다시 올려보내지 않는다 — uvicorn 의 핸들러가 같은 줄을 한 번 더 찍는다.
    logger.propagate = False


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """받은 것을 쓰고, 없으면 만들고, **언제나 돌려준다.**

    안 돌려주면 화면이 「이 요청이 어느 줄이었나」를 물어볼 수 없다.
    """
    request_id = request.headers.get(REQUEST_ID_HEADER) or uuid4().hex
    token = _request_id.set(request_id)
    try:
        response = await call_next(request)
    finally:
        _request_id.reset(token)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response
