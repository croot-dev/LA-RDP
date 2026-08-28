"""어떤 실패도 무한 재시도되지 않음 (`OR-102`)

재현된 결함 — 제출 중 나는 4xx·5xx 가 `fail()` 로 가지만 `attempt` 가 0 이라
`attempt >= max_attempt` 가 영원히 거짓이었음:

    1주기: attempt=0 status=REQUESTED
   10주기: attempt=0 status=REQUESTED     ← 30초마다 영원히

실패를 셋으로 가름.

- `Transient`   지금은 안 됨 → `release()`. `attempt` 그대로
- `Permanent`   다시 보내도 같음 → `attempt` 와 무관하게 1회에 `FAILED`
- 그 외(5xx)    있는데 깨짐 → `attempt` +1, 한계에서 `FAILED`

**SQL 은 여기서 안 봄** (`test_attempt_is_scoped_to_the_run` 담당). 여기서 보는 것은
「어떤 예외가 어떤 처리로 가는가」이고, 그 판정이 재시도 여부를 정함.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ardp.app.orchestrator.adapters.component import (  # noqa: E402
    PERMANENT_CODES,
    ComponentClient,
    ComponentUnreachable,
    ContractViolation,
    Overloaded,
    Permanent,
    Transient,
)
from ardp.app.orchestrator.adapters.protocol import ExecuteRequest  # noqa: E402
from ardp.app.orchestrator.stages.runner import run_stage  # noqa: E402
from ardp.app.orchestrator.stages.table import stage_of  # noqa: E402
from ardp.app.orchestrator.state import PipelineRun, RunStatus, RunType  # noqa: E402

REQUEST = ExecuteRequest(
    input_uri="http://seaweedfs:8888/buckets/ardp/job/12/a.pdf",
    output_uri="http://seaweedfs:8888/buckets/ardp/job/12/ardp-extractor/018f/",
    callback_url="http://orchestrator:3071/callback/018f?t=tok",
)


# ── ① 분류 — 어떤 응답이 어떤 예외가 되는가 ──────────────────────────


def _client(handler) -> ComponentClient:
    return ComponentClient("http://fake", transport=httpx.MockTransport(handler))


def _responds(code: int, body: dict | None = None):
    return lambda request: httpx.Response(code, json=body if body is not None else {})


@pytest.mark.parametrize("code", sorted(PERMANENT_CODES))
def test_a_bad_request_is_permanent(code: int) -> None:
    """400·401·403·404·409·422 는 다시 보내도 같음 — 1회에 확정."""
    with _client(_responds(code)) as client, pytest.raises(Permanent):
        client.execute(REQUEST, run="main")


@pytest.mark.parametrize("code", [500, 502, 504])
def test_a_server_error_is_neither_transient_nor_permanent(code: int) -> None:
    """5xx 는 「있는데 깨졌다」 — `attempt` 를 올리며 한계까지 재시도."""
    with _client(_responds(code)) as client:
        with pytest.raises(httpx.HTTPStatusError) as caught:
            client.execute(REQUEST, run="main")
    assert not isinstance(caught.value, Transient), "5xx 를 일시적 신호로 다루면 영원히 재시도된다"
    assert not isinstance(caught.value, Permanent), "5xx 를 즉시 확정하면 순간 장애가 곧 격리다"


@pytest.mark.parametrize("code", [429, 503])
def test_backpressure_is_transient(code: int) -> None:
    """429·503 은 정상적인 백프레셔. 잠깐 바빴다는 이유로 격리되면 안 됨."""
    with _client(_responds(code)) as client, pytest.raises(Transient):
        client.execute(REQUEST, run="main")


def test_an_unopened_module_is_permanent() -> None:
    """404 는 우리 표가 틀린 것 — 보내 봐야 전부 404."""
    with _client(_responds(404)) as client, pytest.raises(ContractViolation) as caught:
        client.execute(REQUEST, run="parse")
    assert isinstance(caught.value, Permanent), "ContractViolation 이 Permanent 가 아니다"


def test_accepted_false_is_permanent() -> None:
    """202 인데 `accepted:false` — 받았다는 건지 아닌지 알 수 없음.

    조용히 `RUNNING` 으로 올리면 그 run 은 타임아웃까지 매달림.
    """
    with _client(_responds(202, {"accepted": False})) as client:
        with pytest.raises(Permanent):
            client.execute(REQUEST, run="main")


def test_a_refused_connection_is_transient() -> None:
    """연결 거부는 「지금 없다」. 교체 중이 여기 해당."""

    def refuse(request):
        raise httpx.ConnectError("connection refused")

    with _client(refuse) as client, pytest.raises(ComponentUnreachable):
        client.execute(REQUEST, run="main")


# ── ② 처리 — 분류가 실제로 다른 전이를 부르는가 ──────────────────────


class CountingRepo:
    """`fail()` 이 «세는» 것을 흉내. 실제 SQL 은 계약 테스트가 봄.

    `attempt` 의 뜻을 그대로 구현 — 202 를 받았거나(`mark_running`) 보내려다
    진짜로 실패한(`fail`) 횟수. `Transient` 는 안 셈.
    """

    def __init__(self, *, max_attempt: int = 3) -> None:
        self.attempt = 0
        self.status = RunStatus.REQUESTED
        self.max_attempt = max_attempt
        self.settled_jobs: list[int] = []
        self.events: list[str] = []

    def release(self, run_id: str) -> None:
        pass  # 선점만 놓음 — 상태도 attempt 도 안 건드림

    def fail(self, run_id: str, *, error: str, max_attempt: int, permanent: bool = False) -> bool:
        if self.status not in (RunStatus.REQUESTED, RunStatus.RUNNING):
            return False  # 이미 끝난 run 은 안 건드림
        if self.status is RunStatus.REQUESTED:
            self.attempt += 1  # 202 를 못 받았으므로 아직 안 센 시도
        if permanent or self.attempt >= max_attempt:
            self.status = RunStatus.FAILED
            return True
        self.status = RunStatus.REQUESTED
        return False

    def mark_running(self, run_id: str, **_) -> None:
        self.attempt += 1
        self.status = RunStatus.RUNNING

    def record(self, event) -> None:
        self.events.append(event.status.value)

    def settle_job(self, job_id: int) -> bool:
        self.settled_jobs.append(job_id)
        return True

    def commit(self) -> None:
        pass

    def rollback(self) -> None:  # pragma: no cover
        raise AssertionError("되돌릴 일이 없어야 한다")


def _run() -> PipelineRun:
    return PipelineRun(
        run_id="018f-run",
        job_id=12,
        component_id="ardp-extractor",
        run="main",
        status=RunStatus.REQUESTED,
        run_type=RunType.ONE_FILE,
        input_uri="s3://ardp/job/12/ardp-connector/x/a.pdf",
        output_uri="s3://ardp/job/12/ardp-extractor/018f-run/",
    )


def _cycle(repo: CountingRepo, outcome) -> None:
    """제출 주기 1회. 센서가 30초마다 하는 일과 같음."""
    run = _run()
    run.attempt = repo.attempt
    run_stage(
        stage_of("ardp-extractor", "main"),
        repo,
        lambda batch: [(run, outcome)],
        run_ref="manual",
        limit=10,
        stale_claim_minutes=30,
        max_attempt=repo.max_attempt,
        batch=[run],
    )


def test_a_permanent_failure_dies_on_the_first_try() -> None:
    """`Permanent` 1회 → `FAILED`. `attempt` 와 무관."""
    repo = CountingRepo()
    _cycle(repo, Permanent("400 — 요청이 틀렸다"))

    assert repo.status is RunStatus.FAILED, "영구 실패가 대기열로 돌아갔다 — 영원히 재시도된다"
    assert repo.attempt == 1
    assert repo.events == ["FAILED"]


def test_a_server_error_stops_at_the_limit() -> None:
    """5xx 를 `max_attempt` 회 → 마지막에 `FAILED`. **무한 재시도가 없음.**"""
    repo = CountingRepo(max_attempt=3)
    for _ in range(3):
        _cycle(repo, RuntimeError("500 Internal Server Error"))

    assert repo.status is RunStatus.FAILED
    assert repo.attempt == 3


def test_a_server_error_under_the_limit_stays_in_the_queue() -> None:
    """`max_attempt - 1` 회는 `REQUESTED` 유지 — 아직 기회가 남음."""
    repo = CountingRepo(max_attempt=3)
    for _ in range(2):
        _cycle(repo, RuntimeError("500 Internal Server Error"))

    assert repo.status is RunStatus.REQUESTED
    assert repo.attempt == 2
    assert not repo.events, "확정 전인데 계보에 FAILED 를 남겼다"


def test_a_transient_signal_never_counts() -> None:
    """`Transient` 100회에도 `attempt` 가 0.

    컴포넌트가 오래 안 떠 있다는 이유로 run 이 격리되면 안 됨 — run 에는 잘못이 없음.
    """
    repo = CountingRepo()
    for _ in range(100):
        _cycle(repo, Overloaded(retry_after=5.0))

    assert repo.attempt == 0
    assert repo.status is RunStatus.REQUESTED
    assert not repo.settled_jobs, "일시적 신호에 Job 을 닫았다"


def test_a_failed_callback_does_not_count_twice() -> None:
    """`RUNNING` 에서 온 실패는 +0 — `mark_running()` 이 이미 셌음.

    둘 다 세면 1번 보내고 1번 실패했을 뿐인데 2가 되고,
    한계 3이 「2번 만에 죽는다」로 바뀜.
    """
    repo = CountingRepo(max_attempt=3)
    repo.mark_running("018f-run")  # 202 수신 — 여기서 1
    assert repo.attempt == 1

    repo.fail("018f-run", error="컴포넌트가 실패를 알림", max_attempt=3)
    assert repo.attempt == 1, "콜백 실패가 attempt 를 두 번 올렸다"
