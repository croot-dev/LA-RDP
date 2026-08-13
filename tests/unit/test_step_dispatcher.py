"""디스패처 — **「단계를 누가 담당하는가」가 한 표에서 읽히는가.**

`JobRunnerPort` 를 대체한 자리다. 여기서 지키는 것은 셋이다.

  (a) 담당이 없는 단계는 «조용히» 넘어가지 않는다 — 어느 단계가 왜 못 도는지 말한다
  (b) 담당 컴포넌트의 오류 메시지가 그대로 올라온다 — 여기서 다시 쓰면 원인이 흐려진다
  (c) 요청·응답의 모양은 계약(`ardp.core.contract`)이 소유한다 — 손으로 dict 를 만들지 않는다
"""

from __future__ import annotations

import httpx
import pytest
from ardp.app.orchestrator.dispatcher import (
    COMPONENT_OF,
    ENDPOINT_OF,
    DispatchSettings,
    HttpStepDispatcher,
)
from ardp.app.orchestrator.ports import StepNotDispatchable
from ardp.core.contract import ArtifactRef, StepManifest, StepName, StepRequest, to_dict


def request_for(step: StepName = StepName.COLLECT) -> StepRequest:
    return StepRequest(
        run_id="run-abc",
        step=step.value,
        partition="2026-08-13|spec-1",
        operation_version="1",
    )


@pytest.fixture
def dispatcher() -> HttpStepDispatcher:
    return HttpStepDispatcher(DispatchSettings(connector_url="http://connector:8100"))


# ── (a) 담당 ─────────────────────────────────────────────────────────
def test_the_wired_step_resolves_to_its_component(dispatcher) -> None:
    assert dispatcher.endpoint_for(StepName.COLLECT) == (
        "http://connector:8100/data-connector/step"
    )


def test_a_step_without_an_owner_is_refused_loudly(dispatcher) -> None:
    """**빈 결과를 돌려주면 자산이 «성공한 채로» 아무것도 안 하고 끝난다.**"""
    with pytest.raises(StepNotDispatchable) as raised:
        dispatcher.endpoint_for(StepName.EMBED)
    assert "embed" in str(raised.value)


def test_an_empty_address_is_refused(dispatcher) -> None:
    """주소가 비면 「설정했는데 안 된다」와 「아직 없다」가 구분되어야 한다."""
    blank = HttpStepDispatcher(DispatchSettings(connector_url=""))
    with pytest.raises(StepNotDispatchable) as raised:
        blank.endpoint_for(StepName.COLLECT)
    assert "CONNECTOR_URL" in str(raised.value)


def test_every_step_appears_in_the_table() -> None:
    """**표에 없는 단계는 «잊힌» 단계다.**

    담당이 없는 것과 표에서 빠진 것은 다르다. 빠지면 KeyError 로 죽고, 그 메시지는
    「누가 담당해야 하는가」를 말해 주지 못한다.
    """
    missing = [s.value for s in StepName.sequence() if s not in COMPONENT_OF]
    assert not missing, f"담당표에 없는 단계: {missing}"


def test_every_named_component_has_an_endpoint() -> None:
    unknown = sorted({c for c in COMPONENT_OF.values() if c} - set(ENDPOINT_OF))
    assert not unknown, f"주소를 모르는 컴포넌트가 담당으로 적혀 있다: {unknown}"


# ── (b) · (c) 실제 호출 ──────────────────────────────────────────────
def test_the_request_goes_out_as_the_contract_shape(monkeypatch) -> None:
    """손으로 dict 를 만들지 않는다 — 나가는 모양과 들어오는 모양이 한 코드에서 나온다."""
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        seen.update(json.loads(request.content))
        manifest = StepManifest(
            external_id="run-abc:collect",
            run_id="run-abc",
            step="collect",
            partition="2026-08-13|spec-1",
            outputs=(
                ArtifactRef(
                    kind="documents",
                    uri="s3://ardp/runs/run-abc/documents.jsonl",
                    digest="sha256:abc",
                    record_count=2,
                ),
            ),
        )
        return httpx.Response(200, json=to_dict(manifest))

    _patch_client(monkeypatch, handler)
    dispatcher = HttpStepDispatcher(DispatchSettings(connector_url="http://connector:8100"))
    result = dispatcher.submit(request_for())

    assert seen["run_id"] == "run-abc" and seen["step"] == "collect"
    assert isinstance(result, StepManifest), "봉투가 계약 타입으로 돌아오지 않았다"
    assert result.record_count == 2


def test_the_components_own_message_comes_up(monkeypatch) -> None:
    """**여기서 다시 쓰면 원인이 흐려진다.**"""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"detail": "확정되지 않은 정의는 수집하지 않는다"})

    _patch_client(monkeypatch, handler)
    dispatcher = HttpStepDispatcher(DispatchSettings(connector_url="http://connector:8100"))
    with pytest.raises(StepNotDispatchable) as raised:
        dispatcher.submit(request_for())
    assert "확정되지 않은 정의" in str(raised.value)


def _patch_client(monkeypatch, handler) -> None:
    """`httpx.Client` 를 MockTransport 로 바꾼다. 네트워크 없이 «실제 경로»를 지난다."""
    real = httpx.Client

    def factory(**kwargs):
        return real(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(httpx, "Client", factory)
