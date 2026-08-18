"""외주 규약.

외주 이미지가 없어도 **규약은 검사할 수 있어야 한다.** 없다고 비워 두면
이미지가 도착한 날 처음 확인하게 되고, 그날은 이미 늦다.
"""

from __future__ import annotations

import httpx
import pytest

from ardp.app.pipeline.adapters.outsourced import (
    ComponentUnreachable,
    JobState,
    OutsourcedComponent,
    Overloaded,
    budget,
)


def component(handler) -> OutsourcedComponent:
    return OutsourcedComponent("http://outsourced", transport=httpx.MockTransport(handler))


# ── in-flight 예산 (6.2) ─────────────────────────────────────────────


def test_the_budget_is_what_is_left_of_the_ceiling() -> None:
    assert budget(limit=100, in_flight=40, chunk_size=500) == 60


def test_the_chunk_size_still_caps_the_budget() -> None:
    assert budget(limit=10_000, in_flight=0, chunk_size=500) == 500


def test_an_exhausted_budget_is_zero_not_negative() -> None:
    """음수가 나오면 LIMIT 에 그대로 들어가 쿼리가 깨진다."""
    assert budget(limit=100, in_flight=140, chunk_size=500) == 0


# ── 제출 ─────────────────────────────────────────────────────────────


def test_submit_returns_the_job_reference() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/jobs"
        return httpx.Response(200, json={"job_id": "ext-8f31a"})

    with component(handler) as client:
        assert client.submit(input_uri="s3://raw/x", output_uri="s3://extract/x") == "ext-8f31a"


def test_a_429_is_backpressure_not_an_error() -> None:
    """`Overloaded` 로 구분되어야 러너가 재시도 횟수를 올리지 않는다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "30"})

    with component(handler) as client:
        with pytest.raises(Overloaded) as caught:
            client.submit(input_uri="s3://raw/x", output_uri="s3://extract/x")
    assert caught.value.retry_after == 30.0


def test_a_500_is_a_real_error() -> None:
    """서버 오류는 파일 단위 실패로 격리되어야 한다 — 백프레셔와 다르다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    with component(handler) as client:
        with pytest.raises(httpx.HTTPStatusError):
            client.submit(input_uri="s3://raw/x", output_uri="s3://extract/x")


def test_a_response_without_a_job_reference_is_rejected() -> None:
    """작업번호가 없으면 폴링할 수 없다 — 「제출됐다」로 넘어가면 영영 잃는다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    with component(handler) as client:
        with pytest.raises(ComponentUnreachable):
            client.submit(input_uri="s3://raw/x", output_uri="s3://extract/x")


def test_an_unreachable_component_does_not_look_like_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("연결 거부")

    with component(handler) as client:
        with pytest.raises(ComponentUnreachable):
            client.submit(input_uri="s3://raw/x", output_uri="s3://extract/x")


# ── 폴링 ─────────────────────────────────────────────────────────────


def test_polling_asks_about_the_whole_batch_at_once() -> None:
    """건당 조회는 규모를 못 버틴다 — 10만 건 × 2분 주기면 초당 800 요청이다."""
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        asked = json.loads(request.content)["job_ids"]
        calls.append(len(asked))
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "job_id": ref,
                        "state": "succeeded",
                        "output_uri": f"s3://extract/{ref}",
                        "component_version": "extractor-1.4.2",
                    }
                    for ref in asked
                ]
            },
        )

    with component(handler) as client:
        answers = client.poll([f"ext-{i}" for i in range(500)])

    assert calls == [500], "한 번에 묻지 않았다"
    assert len(answers) == 500
    assert answers["ext-0"].component_version == "extractor-1.4.2"


def test_a_running_job_is_reported_as_running() -> None:
    """아직 도는 건은 그대로 둬야 한다. 전이시키면 산출물 없이 넘어간다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"jobs": [{"job_id": "ext-1", "state": "running"}]})

    with component(handler) as client:
        assert client.poll(["ext-1"])["ext-1"].state is JobState.RUNNING


def test_polling_nothing_asks_nothing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("빈 배치로 요청을 보냈다")

    with component(handler) as client:
        assert client.poll([]) == {}
