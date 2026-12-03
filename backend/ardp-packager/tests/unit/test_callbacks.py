"""콜백 전송. 타임아웃 · 재시도 간격 · 4xx · 5xx · 잘못된 주소 처리 (component-surface.md §4)."""

from __future__ import annotations

import httpx
from ardp_packager import callbacks


def test_callback_retries_5xx_then_stops_on_success(monkeypatch) -> None:
    calls: list[str] = []

    def post(url, json, timeout):  # noqa: A002
        calls.append(url)
        return httpx.Response(503 if len(calls) < 3 else 200)

    monkeypatch.setattr(callbacks.httpx, "post", post)
    monkeypatch.setattr(callbacks, "_sleep", lambda seconds: None)

    callbacks.send_callback("http://cb", {})

    assert len(calls) == 3


def test_callback_does_not_retry_4xx(monkeypatch) -> None:
    calls: list[str] = []

    def post(url, json, timeout):  # noqa: A002
        calls.append(url)
        return httpx.Response(422)

    monkeypatch.setattr(callbacks.httpx, "post", post)
    monkeypatch.setattr(callbacks, "_sleep", lambda seconds: None)

    callbacks.send_callback("http://cb", {})

    assert len(calls) == 1


def test_callback_gives_up_quietly_when_unreachable(monkeypatch) -> None:
    calls: list[str] = []

    def post(url, json, timeout):  # noqa: A002
        calls.append(url)
        raise httpx.ConnectError("연결 거부")

    monkeypatch.setattr(callbacks.httpx, "post", post)
    monkeypatch.setattr(callbacks, "_sleep", lambda seconds: None)

    callbacks.send_callback("http://cb", {})

    assert len(calls) == 3


def test_callback_with_an_invalid_url_is_logged_not_raised(monkeypatch) -> None:
    calls: list[str] = []

    def post(url, json, timeout):  # noqa: A002
        calls.append(url)
        raise httpx.InvalidURL("잘못된 주소")

    monkeypatch.setattr(callbacks.httpx, "post", post)
    monkeypatch.setattr(callbacks, "_sleep", lambda seconds: None)

    callbacks.send_callback("not a url", {})

    assert len(calls) == 1


def test_callback_posts_the_body_with_a_30s_timeout_and_waits_2_then_4(monkeypatch) -> None:
    posts: list[tuple[str, dict, float]] = []
    waits: list[float] = []

    def post(url, json, timeout):  # noqa: A002
        posts.append((url, json, timeout))
        return httpx.Response(500)

    monkeypatch.setattr(callbacks.httpx, "post", post)
    monkeypatch.setattr(callbacks, "_sleep", waits.append)

    callbacks.send_callback("http://cb", {"status": "COMPLETED"})

    assert posts == [("http://cb", {"status": "COMPLETED"}, 30)] * 3
    assert waits == [2, 4]
