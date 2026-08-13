"""오케스트레이터가 컴포넌트에 «묻는» 길.

원천 목록은 코드에 없다 — 고객이 등록하고 확정한 것이 원천이다. 그래서
오케스트레이터는 스스로 탐색하지 않고 담당 컴포넌트에 묻는다.

여기서 지키는 것은 둘.

  (a) **확정된 것만** 원천이다 — draft 를 원천으로 세면 고르는 중인 목록이 돈다
  (b) 못 물었을 때 «없다»고 하지 않는다 — 빈 목록은 「원천이 없다」와 구분되지 않는다
"""

from __future__ import annotations

import httpx
import pytest
from ardp.app.orchestrator.dispatcher import ComponentQuery, DispatchSettings


def _patch(monkeypatch, handler) -> None:
    real = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw)
    )


def test_only_applied_specs_are_asked_for(monkeypatch) -> None:
    """**draft 를 원천으로 세면 «고르는 중»인 목록이 파이프라인에 들어간다.**"""
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(
            200,
            json=[
                {"id": "spec-1", "name": "고객 상담", "state": "applied"},
                {"id": "spec-2", "name": "리포트", "state": "applied"},
            ],
        )

    _patch(monkeypatch, handler)
    found = ComponentQuery(DispatchSettings(connector_url="http://connector:8100")).applied_specs()

    assert found == ["spec-1", "spec-2"]
    assert "state=applied" in seen["url"], "확정 필터를 걸지 않았다"
    assert seen["url"].startswith("http://connector:8100/data-connector/specs")


def test_a_component_error_is_raised_not_swallowed(monkeypatch) -> None:
    """**빈 목록은 「원천이 없다」와 구분되지 않는다.** 센서가 그 구분을 해야 한다."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "not ready"})

    _patch(monkeypatch, handler)
    with pytest.raises(httpx.HTTPStatusError):
        ComponentQuery(DispatchSettings(connector_url="http://connector:8100")).applied_specs()


def test_an_unexpected_shape_is_not_guessed(monkeypatch) -> None:
    """목록이 아닌 것이 오면 «추측해서» 원천을 만들어 내지 않는다."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"specs": []})

    _patch(monkeypatch, handler)
    assert ComponentQuery(DispatchSettings(connector_url="http://c:1")).applied_specs() == []
