"""상태 4가지를 마지막 테스트 결과 하나에서 만든다 (spec 6장)."""

from __future__ import annotations

from connector.domain import Page
from connector.enums import ConnectionStatus, ScanStatus, status_from_probe


def test_reaching_fast_is_ok():
    assert status_from_probe(True, latency_ms=96, warn_latency_ms=1000) == ConnectionStatus.OK


def test_reaching_slowly_needs_a_look():
    """목업의 응답 지연 1.8초가 확인 필요 상태로 보이는 근거다."""
    assert status_from_probe(True, latency_ms=1800, warn_latency_ms=1000) == (
        ConnectionStatus.WARNING
    )


def test_not_reaching_is_an_error():
    assert status_from_probe(False, latency_ms=12, warn_latency_ms=1000) == ConnectionStatus.ERROR


def test_status_values_are_lowercase():
    """DB 에 소문자로 저장한다. 필터가 'OK' 인지 'ok' 인지 매번 확인하지 않기 위해서다."""
    assert ConnectionStatus.OK == "ok"
    assert ScanStatus.INTERRUPTED == "interrupted"


def test_total_pages_rounds_up():
    """화면이 페이지 번호 목록을 그리려면 마지막 조각도 한 페이지로 세어야 한다."""
    assert Page(items=[], page=1, size=10, total=42).total_pages == 5


def test_total_pages_of_an_empty_list_is_one():
    """0 페이지짜리 화면은 없다. 빈 목록도 1페이지로 보여준다."""
    assert Page(items=[], page=1, size=10, total=0).total_pages == 1
