"""콘솔 로그 형식. 실제 `logging_config`를 적용한 출력으로 시각 · 식별자 · 콜백 로그를 확인한다."""

from __future__ import annotations

import io
import logging
import threading
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from ardp_packager import callbacks, service
from ardp_packager.bundling.workflow import Target
from ardp_packager.logs import (
    AccessLogFormatter,
    ConsoleFormatter,
    configure,
    fields,
    run_context,
)

#: 2026-11-30 14:32:05.012 KST
AT = datetime(2026, 11, 30, 5, 32, 5, 12000, tzinfo=UTC).timestamp()
RUN_A = "7c1e9a02-0000-4000-8000-000000000000"
RUN_B = "8d2f0b13-0000-4000-8000-000000000000"
TOKEN = "SECRET-TOKEN-123"
URL = f"http://orchestrator.test:3071/callback/{RUN_A}?t={TOKEN}"
_TOUCHED = ("", "uvicorn", "uvicorn.error", "uvicorn.access", "httpx", "httpcore", "ardp-packager")


def _record(name: str, msg: str, args=None, **extra) -> logging.LogRecord:
    record = logging.LogRecord(name, logging.INFO, __file__, 1, msg, args, None)
    record.created = AT
    record.__dict__.update(extra)
    return record


@pytest.fixture()
def console():
    """실제 설정을 적용하고 끝나면 로거 상태를 되돌린다. 출력은 (stderr, stdout) 줄 목록이다."""
    saved = {
        name: (lg.handlers[:], lg.level, lg.propagate)
        for name in _TOUCHED
        for lg in [logging.getLogger(name)]
    }
    err, out = io.StringIO(), io.StringIO()
    configure("info", stderr=err, stdout=out)

    def lines() -> tuple[list[str], list[str]]:
        return err.getvalue().splitlines(), out.getvalue().splitlines()

    yield lines
    for name, (handlers, level, propagate) in saved.items():
        lg = logging.getLogger(name)
        lg.handlers[:] = handlers
        lg.setLevel(level)
        lg.propagate = propagate


def test_time_is_kst_with_milliseconds_and_offset() -> None:
    line = ConsoleFormatter().format(_record("ardp-packager", "봉인 완료"))

    assert line == "2026-11-30T14:32:05.012+09:00 INFO ardp-packager 봉인 완료"


def test_access_line_keeps_uvicorn_request_line_and_status() -> None:
    record = _record(
        "uvicorn.access",
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:53124", "POST", "/bundling/execute", "1.1", 202),
    )

    line = AccessLogFormatter().format(record)

    assert line == (
        "2026-11-30T14:32:05.012+09:00 INFO uvicorn.access "
        '127.0.0.1:53124 - "POST /bundling/execute HTTP/1.1" 202 Accepted'
    )


def test_run_ids_come_before_event_fields_and_odd_values_are_quoted() -> None:
    with run_context(job_id=81, run_id=RUN_A):
        extra = fields(error="접속 거부 a=b", attempt=None)
        record = _record("ardp-packager", "발행 실패", **extra)
        line = ConsoleFormatter().format(record)

    assert line.endswith(f'발행 실패 job_id=81 run_id={RUN_A} error="접속 거부 a=b"')


def test_logs_without_a_run_print_without_fields(console) -> None:
    logging.getLogger("botocore").warning("라이브러리 경고")
    logging.getLogger("uvicorn.error").info("Started server process [1]")

    err, _ = console()
    assert len(err) == 2
    assert err[0].endswith(" WARNING botocore 라이브러리 경고")
    assert err[1].endswith(" INFO uvicorn.error Started server process [1]")


def test_access_log_goes_out_once_in_the_shared_format(console) -> None:
    logging.getLogger("uvicorn.access").info(
        '%s - "%s %s HTTP/%s" %d', "127.0.0.1:53124", "POST", "/bundling/execute", "1.1", 202
    )

    err, out = console()
    assert err == []
    assert len(out) == 1
    assert out[0].endswith(
        ' INFO uvicorn.access 127.0.0.1:53124 - "POST /bundling/execute HTTP/1.1" 202 Accepted'
    )


def _posts(monkeypatch, *answers) -> list[tuple[str, dict]]:
    calls: list[tuple[str, dict]] = []
    queue = list(answers)

    def post(url, json, timeout):  # noqa: A002
        calls.append((url, json))
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return httpx.Response(answer)

    monkeypatch.setattr(callbacks.httpx, "post", post)
    monkeypatch.setattr(callbacks, "_sleep", lambda seconds: None)
    return calls


def test_callback_503_then_200_logs_one_retry_then_success(console, monkeypatch) -> None:
    calls = _posts(monkeypatch, 503, 200)

    with run_context(job_id=81, run_id=RUN_A):
        callbacks.send_callback(URL, {"status": "COMPLETED"})

    err, _ = console()
    assert [line.split(" ", 1)[1] for line in err] == [
        f"WARNING ardp-packager 콜백 재시도 job_id=81 run_id={RUN_A} status_code=503 attempt=1",
        f"INFO ardp-packager 콜백 전송 완료 job_id=81 run_id={RUN_A} status_code=200 attempt=2",
    ]
    assert calls == [(URL, {"status": "COMPLETED"})] * 2


def test_callback_4xx_logs_a_rejection_and_stops(console, monkeypatch) -> None:
    calls = _posts(monkeypatch, 404)

    with run_context(job_id=81, run_id=RUN_A):
        callbacks.send_callback(URL, {})

    err, _ = console()
    assert [line.split(" ", 1)[1] for line in err] == [
        f"ERROR ardp-packager 콜백 거절 job_id=81 run_id={RUN_A} status_code=404 attempt=1",
    ]
    assert len(calls) == 1


def test_callback_connection_errors_retry_then_give_up_without_status(console, monkeypatch) -> None:
    error = httpx.ConnectError(f"연결 거부 {URL}")
    _posts(monkeypatch, error, error, error)

    callbacks.send_callback(URL, {})

    err, _ = console()
    assert [line.split(" ", 1)[1] for line in err] == [
        "WARNING ardp-packager 콜백 재시도 attempt=1 error=ConnectError",
        "WARNING ardp-packager 콜백 재시도 attempt=2 error=ConnectError",
        "ERROR ardp-packager 콜백 전송 포기 attempt=3 error=ConnectError",
    ]


def test_the_callback_token_never_reaches_the_console(console, monkeypatch) -> None:
    _posts(monkeypatch, httpx.ConnectError(URL), 503, 200)
    callbacks.send_callback(URL, {})
    _posts(monkeypatch, httpx.InvalidURL(URL))
    callbacks.send_callback(URL, {})
    # httpx 는 INFO 에서 요청 URL 을 그대로 남긴다
    logging.getLogger("httpx").info('HTTP Request: POST %s "HTTP/1.1 200 OK"', URL)

    err, out = console()
    assert err and all(TOKEN not in line and "?t" not in line for line in err + out)
    assert len(err) == len(set(err)) == 4


def test_two_concurrent_seals_keep_their_own_ids_through_the_callback(console, monkeypatch) -> None:
    both_sealing = threading.Barrier(2, timeout=5)

    def seal(target, *args, **kwargs):
        both_sealing.wait()
        return SimpleNamespace(documents=target.job_id - 80, tar_uri=f"{target.prefix}p.tar.gz")

    monkeypatch.setattr(service, "seal", seal)
    monkeypatch.setattr(service, "callback_status", lambda sealed, target: "{}")
    _posts(monkeypatch, 200, 200)

    def run(job_id: int, run_id: str) -> None:
        target = Target.of(f"s3://ardp/job/{job_id}/7/{run_id}/")
        request = service.ExecuteIn(
            input_uri="s3://ardp/", output_uri=target.prefix, callback_url=URL
        )
        service._run_bundling(None, None, target, request)

    threads = [
        threading.Thread(target=run, args=(81, RUN_A)),
        threading.Thread(target=run, args=(82, RUN_B)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    err, _ = console()
    for job_id, run_id, documents in ((81, RUN_A, 1), (82, RUN_B, 2)):
        mine = [line for line in err if f"job_id={job_id} " in line]
        assert [line.split(" ", 3)[3] for line in mine] == [
            f"봉인 완료 job_id={job_id} run_id={run_id} documents={documents}",
            f"콜백 전송 완료 job_id={job_id} run_id={run_id} status_code=200 attempt=1",
        ]
    assert len(err) == 4
