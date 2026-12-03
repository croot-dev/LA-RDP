"""작업 결과를 `callback_url`로 보낸다. 본문은 만들지 않고 전송과 재시도만 맡는다.

전송 중 HTTP 오류가 발생하거나 서버가 5xx로 응답하면 재시도한다.
4xx 응답을 받으면 전송을 종료한다. 재시도 규칙은 `contracts/component-surface.md`를 따른다.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from .logs import fields

#: 콜백 전송 시도 횟수. 첫 시도를 포함한다.
CALLBACK_ATTEMPTS = 3
#: 시도 한 번의 HTTP 타임아웃(초).
CALLBACK_TIMEOUT = 30
log = logging.getLogger("ardp-packager")
#: 재시도 사이의 대기. 테스트에서 교체한다.
_sleep = time.sleep


def send_callback(url: str, body: dict[str, Any]) -> None:
    """지정한 URL로 작업 결과를 POST 요청의 본문에 담아 전송한다.

    시도 사이에 2초, 4초를 기다린다. 주소가 잘못되었으면 다시 보내지 않는다.
    마지막 시도까지 실패하면 오류를 기록하고 전송을 종료한다.

    로그에는 URL과 예외 메시지를 남기지 않는다. URL의 쿼리에 콜백 토큰이 있고, httpx의
    예외 메시지에도 URL이 들어갈 수 있기 때문이다. 실행은 `run_context`의 식별자로 찾는다.
    """
    for attempt in range(1, CALLBACK_ATTEMPTS + 1):
        try:
            response = httpx.post(url, json=body, timeout=CALLBACK_TIMEOUT)
        except httpx.InvalidURL as exc:
            log.error("콜백 주소 오류", extra=fields(attempt=attempt, error=type(exc).__name__))
            return
        except httpx.HTTPError as exc:
            status_code, error = None, type(exc).__name__
        else:
            if response.status_code < 500:
                _log_final_response(response.status_code, attempt)
                return
            status_code, error = response.status_code, None
        detail = fields(status_code=status_code, attempt=attempt, error=error)
        if attempt < CALLBACK_ATTEMPTS:
            log.warning("콜백 재시도", extra=detail)
            _sleep(2**attempt)
        else:
            log.error("콜백 전송 포기", extra=detail)


def _log_final_response(status_code: int, attempt: int) -> None:
    # 5xx 미만은 다시 보내지 않는다. 2xx만 수신 성공이고 나머지는 수신 측이 받지 않은 것이다
    if 200 <= status_code < 300:
        log.info("콜백 전송 완료", extra=fields(status_code=status_code, attempt=attempt))
    else:
        log.error("콜백 거절", extra=fields(status_code=status_code, attempt=attempt))


__all__ = ["CALLBACK_ATTEMPTS", "CALLBACK_TIMEOUT", "send_callback"]
