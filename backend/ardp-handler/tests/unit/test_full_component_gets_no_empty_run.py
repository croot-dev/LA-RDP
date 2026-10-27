"""컴포넌트가 in-flight 상한까지 처리 중이면 센서는 발송 런을 띄우지 않는다.

`has_work` 가 `REQUESTED` 가 있는지만 보면, 상한이 찬 동안 센서가 틱마다 발송 런을
띄우고 그 런은 0건을 선점하고 끝난다 (빈 런). 런마다 프로세스 2개를 띄우고 런 기록이
남는다. 센서는 발송 런과 같은 계산(`min(chunk_size, 상한 − 처리 중)`)으로 미리 거른다.
"""

from __future__ import annotations

from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external

LIMIT = 200


def _has_work(monkeypatch: pytest.MonkeyPatch, *, running: int, requested: bool) -> bool:
    settings = OrchestratorSettings(
        pg_dsn="postgresql://unused",
        handler_callback_url="http://handler-api:3071",
        callback_secret="test",
        in_flight_limit_extractor=LIMIT,
        chunk_size=200,
        _env_file=None,
    )
    repo = SimpleNamespace(
        module=lambda *_: SimpleNamespace(module_id=2),
        open_count=lambda _: running,
        open_count_in=lambda *_, **__: running,
        pending=lambda *_, **__: requested,
    )
    monkeypatch.setattr(external, "OrchestratorSettings", lambda: settings)
    monkeypatch.setattr(external, "connect", lambda _: nullcontext(None))
    monkeypatch.setattr(external, "Transitions", lambda _: repo)
    return external.has_work("ardp-extractor", "main")


def test_full_component_is_skipped(monkeypatch):
    assert _has_work(monkeypatch, running=LIMIT, requested=True) is False


def test_one_slot_left_is_work(monkeypatch):
    assert _has_work(monkeypatch, running=LIMIT - 1, requested=True) is True


def test_empty_queue_is_skipped(monkeypatch):
    assert _has_work(monkeypatch, running=0, requested=False) is False
