"""패키저 콘솔 로그의 형식과 실행 문맥을 정의한다.

한 줄은 `시각 레벨 로거 메시지 필드` 순서다. 업무 로그와 Uvicorn 로그가 같은 시각 형식을 쓴다.

    2026-11-30T14:32:07.184+09:00 INFO ardp-packager 봉인 완료 job_id=81 run_id=… documents=3

`run_context()` 안에서 남긴 로그에는 `job_id` · `run_id`가 붙는다. 이벤트별 값은
`extra=fields(...)`로 넘긴다.
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from typing import Any

from uvicorn.logging import AccessFormatter

#: 로그 시각의 시간대. 호스트와 컨테이너의 TZ 설정이 달라도 같은 시각을 찍기 위해
#: 레코드 생성 시각을 고정 오프셋으로 직접 변환한다.
_KST = timezone(timedelta(hours=9))
_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s%(fields_text)s"
_ACCESS_FORMAT = (
    '%(asctime)s %(levelname)s %(name)s %(client_addr)s - "%(request_line)s" %(status_code)s'
    "%(fields_text)s"
)
#: 현재 작업의 `job_id` · `run_id`. 백그라운드 작업마다 따로 설정해 동시 실행끼리 섞이지 않는다.
_run: ContextVar[dict[str, Any] | None] = ContextVar("ardp_packager_run", default=None)


@contextmanager
def run_context(**ids: Any) -> Iterator[None]:
    """블록 안에서 남긴 로그에 실행 식별자를 붙인다. 값이 None 인 식별자는 생략한다."""
    token = _run.set({key: value for key, value in ids.items() if value is not None})
    try:
        yield
    finally:
        _run.reset(token)


def fields(**values: Any) -> dict[str, Any]:
    """`extra`로 넘길 이벤트 필드를 만든다. 값이 None 인 필드는 출력하지 않는다."""
    return {"event_fields": {key: value for key, value in values.items() if value is not None}}


def _render(record: logging.LogRecord) -> str:
    merged = {**(_run.get() or {}), **getattr(record, "event_fields", {})}
    return "".join(f" {key}={_quote(value)}" for key, value in merged.items())


def _quote(value: Any) -> str:
    # 공백이나 `=`가 든 값은 따옴표로 감싸야 `키=값` 경계가 흐트러지지 않는다
    text = str(value)
    if not text or any(char.isspace() or char in '"=' for char in text):
        return json.dumps(text, ensure_ascii=False)
    return text


class _KstTime(logging.Formatter):
    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:  # noqa: N802
        """레코드 생성 시각을 KST 밀리초 ISO 8601 문자열로 바꾼다."""
        return datetime.fromtimestamp(record.created, _KST).isoformat(timespec="milliseconds")

    def format(self, record: logging.LogRecord) -> str:
        """메시지 뒤에 실행 식별자와 이벤트 필드를 붙인다."""
        record.fields_text = _render(record)
        return super().format(record)


class ConsoleFormatter(_KstTime):
    """업무 로그와 Uvicorn 서버 로그의 형식."""

    def __init__(self, fmt: str = _FORMAT) -> None:
        super().__init__(fmt)


class AccessLogFormatter(_KstTime, AccessFormatter):
    """Uvicorn 접근 로그의 형식. 요청 줄과 응답 코드는 Uvicorn이 만든 값을 그대로 쓴다."""

    def __init__(self, fmt: str = _ACCESS_FORMAT) -> None:
        super().__init__(fmt, use_colors=False)


def configure(level: str, *, stderr: Any = None, stdout: Any = None) -> None:
    """업무 로그 · 라이브러리 로그 · Uvicorn 로그에 콘솔 형식을 적용한다.

    업무 로그와 라이브러리 로그는 루트 로거의 stderr 핸들러로, Uvicorn 서버 로그도 같은 형식으로
    stderr에, 접근 로그는 Uvicorn 기본값처럼 stdout에 한 번씩 나간다. 다시 호출하면 이 함수가
    붙인 핸들러만 바꾼다. `dictConfig`는 이미 붙어 있는 다른 핸들러까지 닫으므로 쓰지 않는다.

    `httpx` · `httpcore`는 `WARNING`으로 고정한다. 이 둘은 `INFO`에서 요청 URL을 그대로
    남기는데, 콜백 URL의 쿼리에 토큰이 들어 있기 때문이다.

    Args:
        level: 루트 · Uvicorn 로거의 레벨. `ARDP_LOG_LEVEL`이다.
        stderr: 업무 · 서버 로그를 쓸 스트림. 미지정 시 `sys.stderr`다. 테스트에서 교체한다.
        stdout: 접근 로그를 쓸 스트림. 미지정 시 `sys.stdout`이다. 테스트에서 교체한다.
    """
    level = level.upper()
    console = _handler(stderr or sys.stderr, ConsoleFormatter())
    access = _handler(stdout or sys.stdout, AccessLogFormatter())
    for name, handler in (("", console), ("uvicorn", console), ("uvicorn.access", access)):
        logger = logging.getLogger(name)
        for old in [h for h in logger.handlers if getattr(h, _OURS, False)]:
            logger.removeHandler(old)
        logger.addHandler(handler)
        logger.setLevel(level)
        # Uvicorn 로그가 루트로도 올라가면 같은 줄이 두 번 찍힌다
        logger.propagate = name == ""
    logging.getLogger("uvicorn.error").setLevel(level)
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)


#: `configure()`가 붙인 핸들러 표시. 다시 호출할 때 이 핸들러만 바꾼다.
_OURS = "_ardp_packager_console"


def _handler(stream: Any, formatter: logging.Formatter) -> logging.Handler:
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    setattr(handler, _OURS, True)
    return handler


__all__ = [
    "AccessLogFormatter",
    "ConsoleFormatter",
    "configure",
    "fields",
    "run_context",
]
