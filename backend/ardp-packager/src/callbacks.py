"""작업 결과를 `callback_url`로 보낸다. 본문은 만들지 않고 전송과 재시도만 맡는다.

전송 중 HTTP 오류가 발생하거나 서버가 5xx로 응답하면 재시도한다.
4xx 응답을 받으면 전송을 종료한다. 재시도 규칙은 `contracts/component-surface.md`를 따른다.
"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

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
    """
    for attempt in range(1, CALLBACK_ATTEMPTS + 1):
        try:
            response = httpx.post(url, json=body, timeout=CALLBACK_TIMEOUT)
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


__all__ = ["CALLBACK_ATTEMPTS", "CALLBACK_TIMEOUT", "send_callback"]
