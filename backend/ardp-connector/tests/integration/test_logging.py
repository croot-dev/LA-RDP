"""**남기지 않으면 물어볼 수 없다.**

이 서비스는 원천에 접속한다. 실패의 절반은 상대 서버 사정이고,
그때 우리가 가진 것이 로그 한 줄뿐인 날이 온다.
"""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from src.api.app import create_app
from src.logging import REQUEST_ID_HEADER, configure, current_request_id


def test_a_record_comes_out_as_one_json_line():
    """**형식이 갈리면 모아 놓고 못 읽는다.**

    사람이 읽기 좋은 여러 줄짜리 예외 덤프는 수집기에서 여러 사건으로 읽힌다.
    """
    configure("INFO")
    formatter = logging.getLogger("connector").handlers[0].formatter
    assert formatter is not None

    record = logging.LogRecord(
        name="connector.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="스캔을 시작한다",
        args=(),
        exc_info=None,
    )
    rendered = formatter.format(record)

    assert len(rendered.splitlines()) == 1
    parsed = json.loads(rendered)
    assert parsed["message"] == "스캔을 시작한다"
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "connector.test"


def test_there_is_no_request_id_outside_a_request():
    """맥락이 없으면 없다고 답한다. 값을 지어내지 않는다."""
    assert current_request_id() is None


def test_the_response_always_carries_a_request_id():
    """요청이 값을 싣지 않아도 응답에는 언제나 실린다."""
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.headers[REQUEST_ID_HEADER]


def test_a_supplied_request_id_comes_back_unchanged():
    """게이트웨이가 붙인 id 를 우리가 갈아치우면 두 로그를 못 잇는다."""
    client = TestClient(create_app())

    response = client.get("/health", headers={REQUEST_ID_HEADER: "given-id-123"})

    assert response.headers[REQUEST_ID_HEADER] == "given-id-123"


def test_a_record_logged_during_the_request_carries_its_id(caplog):
    """형식이 아니라 값을 확인한다. 요청을 처리하는 동안 기록된 레코드가
    그 요청의 id 를 갖고 있는지 `caplog.records` 로 확인한다.

    응답 헤더가 도착했을 때는 미들웨어가 이미 contextvar 를 리셋한 뒤다.
    그래서 값을 나중에 다시 포맷팅해서 비교하지 않는다. 로그를 남기는
    그 순간에 `current_request_id()` 가 반환한 값을 메시지에 실어서,
    응답 헤더와 같은지를 비교한다.

    **여기서 `configure()` 를 다시 부르지 않는다.** `configure()` 는
    `logger.handlers.clear()` 를 하는데, `caplog` 가 이미 이 로거에 붙여 둔
    캡처용 핸들러까지 같이 지워 버린다. 대신 `caplog.set_level` 로 이 로거의
    문턱만 낮춘다 (핵심 안내: propagate=False 라서 기본 설정으론 못 잡을 수 있다).
    """
    logger = logging.getLogger("connector.test")
    app = create_app()

    @app.get("/_log-during-request")
    def _emit() -> dict[str, str]:
        logger.info("request id 는 %s", current_request_id())
        return {"ok": "true"}

    client = TestClient(app)
    caplog.set_level(logging.INFO, logger="connector")

    response = client.get("/_log-during-request", headers={REQUEST_ID_HEADER: "trace-abc"})

    assert response.headers[REQUEST_ID_HEADER] == "trace-abc"
    matching = [r for r in caplog.records if r.name == "connector.test"]
    assert matching
    assert matching[0].getMessage() == "request id 는 trace-abc"


def test_every_record_carries_the_time_it_happened():
    """시각이 없으면 나중에 이 줄이 언제 나온 것인지 답할 수 없다.

    도커가 앞에 붙여 주는 시각은 로그를 파일이나 수집기로 넘기면 사라진다.
    """
    configure("INFO")
    formatter = logging.getLogger("connector").handlers[0].formatter
    assert formatter is not None

    record = logging.LogRecord(
        name="connector.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="스캔을 시작한다",
        args=(),
        exc_info=None,
    )
    record.created = datetime(2026, 9, 21, 8, 24, 9, 722000, tzinfo=UTC).timestamp()

    parsed = json.loads(formatter.format(record))

    assert parsed["time"] == "2026-09-21T08:24:09.722+00:00"


def test_the_time_is_utc_not_the_local_zone():
    """컨테이너의 지역 시간대는 환경마다 다르다. 섞이면 로그를 시간순으로 못 세운다."""
    configure("INFO")
    formatter = logging.getLogger("connector").handlers[0].formatter
    assert formatter is not None

    record = logging.LogRecord(
        name="connector.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="끝났다",
        args=(),
        exc_info=None,
    )

    parsed = json.loads(formatter.format(record))

    assert parsed["time"].endswith("+00:00")


def test_the_time_comes_first_so_a_person_can_scan_the_lines():
    """JSON 은 순서가 의미 없지만 docker logs 로 볼 때는 맨 앞이 읽기 좋다."""
    configure("INFO")
    formatter = logging.getLogger("connector").handlers[0].formatter
    assert formatter is not None

    record = logging.LogRecord(
        name="connector.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="끝났다",
        args=(),
        exc_info=None,
    )

    assert formatter.format(record).startswith('{"time":')
