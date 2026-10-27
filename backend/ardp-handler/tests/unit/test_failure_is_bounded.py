"""어떤 실패도 무한 재시도되지 않음 (`OR-102`)

실패를 셋으로 가름.

- `Transient`   지금은 안 됨 → `release()`. 시도 행 그대로
- `Permanent`   다시 보내도 같음 → 순번과 무관하게 1회에 `FAILED` 확정
- 그 외(5xx)    있는데 깨짐 → 시도 행을 닫고 다음 행. `attempt_seq >= max` 에서 확정

**SQL 은 여기서 안 봄** (`test_attempt_is_scoped_to_the_run` 담당). 여기서 보는 것은
「어떤 예외가 어떤 처리로 가는가」이고, 그 판정이 재시도 여부를 정함.
"""

from __future__ import annotations

import httpx
import pytest
from ardp_handler.adapters.component import (  # noqa: E402
    PERMANENT_CODES,
    ComponentClient,
    ComponentUnreachable,
    ContractViolation,
    Overloaded,
    Permanent,
    Transient,
)
from ardp_handler.adapters.protocol import ExecuteRequest  # noqa: E402
from ardp_handler.stages.runner import run_stage  # noqa: E402
from ardp_handler.stages.table import stage_of  # noqa: E402
from ardp_handler.state import Run, RunStatus, RunType  # noqa: E402

REQUEST = ExecuteRequest(
    input_uri="http://seaweedfs:8888/buckets/ardp/job/12/a.pdf",
    output_uri="http://seaweedfs:8888/buckets/ardp/job/12/5/018f/",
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
    """5xx 는 「있는데 깨졌다」 — 시도 행을 닫고 다음 행, 한계까지 재시도."""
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


def _opens(*paths: str):
    """그 경로들에만 202, 나머지는 404 인 컴포넌트. 부른 경로를 순서대로 남긴다."""
    called: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        called.append(request.url.path)
        if request.url.path in paths:
            return httpx.Response(202, json={"accepted": True, "component_version": "1"})
        return httpx.Response(404, json={})

    return handler, called


def test_execute_tries_the_v1_form_first() -> None:
    """`/v1/{run}/execute` 를 여는 컴포넌트 — 거기서 받으면 다른 형태는 안 부른다."""
    handler, called = _opens("/v1/main/execute")
    with _client(handler) as client:
        client.execute(REQUEST, run="main")
    assert called == ["/v1/main/execute"]


def test_a_component_without_a_version_in_the_path_is_reached() -> None:
    """버전 없는 형태만 여는 컴포넌트(connector 등)도 받는다 — 계약이 두 형태를 허용한다."""
    handler, called = _opens("/main/execute")
    with _client(handler) as client:
        client.execute(REQUEST, run="main")
    assert called == ["/v1/main/execute", "/main/execute"]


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
    """시도-행 모델의 «규약»만 흉내. 실제 SQL 은 계약 테스트가 봄.

    - `fail()` = 지금 시도를 닫고, 한계 안이면 다음 순번의 행을 연다
    - `Transient` 는 `release()` 로 옴 — 행이 그대로라 아무것도 안 변함
    """

    def __init__(self, *, max_attempt: int = 3) -> None:
        self.attempt_seq = 1
        self.status = RunStatus.REQUESTED
        self.max_attempt = max_attempt
        self.settled_jobs: list[int] = []
        self.reasons: list[str] = []

    def release(
        self, run_id: str, *, attempt_seq: int | None = None, delay_seconds: float | None = None
    ) -> None:
        pass  # 선점만 놓음 — 행도 순번도 안 변함

    def fail(
        self,
        run_id: str,
        *,
        status_msg: str,
        max_attempt: int,
        permanent: bool = False,
        attempt_seq: int | None = None,
    ) -> bool:
        if self.status not in (RunStatus.REQUESTED, RunStatus.RUNNING):
            return False  # 이미 끝난 시도는 안 건드림
        self.reasons.append(status_msg)  # 사유가 «이 시도 행»에 남는다
        if permanent or self.attempt_seq >= max_attempt:
            self.status = RunStatus.FAILED
            return True
        self.attempt_seq += 1  # 다음 시도 «행» — 그 행이 곧 대기열
        self.status = RunStatus.REQUESTED
        return False

    def mark_running(self, run_id: str, *, attempt_seq: int | None = None) -> None:
        self.status = RunStatus.RUNNING

    def settle_job(self, job_id: int) -> bool:
        self.settled_jobs.append(job_id)
        return True

    def commit(self) -> None:
        pass

    def rollback(self) -> None:  # pragma: no cover
        raise AssertionError("되돌릴 일이 없어야 한다")


def _run(seq: int = 1) -> Run:
    return Run(
        run_id="018f-run",
        job_id=12,
        module_id=3,
        status=RunStatus.REQUESTED,
        run_type=RunType.ONE_FILE,
        input_uri="s3://ardp/job/12/3/x/result.json",
        attempt_seq=seq,
        component_id=5,
        component_nm="ardp-extractor",
        module_nm="main",
    )


def _cycle(repo: CountingRepo, outcome) -> None:
    """제출 주기 1회. 센서가 30초마다 하는 일과 같음."""
    run = _run(repo.attempt_seq)
    run_stage(
        stage_of("ardp-extractor", "main"),
        repo,
        lambda batch: [(run, outcome)],
        limit=10,
        stale_claim_minutes=30,
        max_attempt=repo.max_attempt,
        batch=[run],
        on_closed=lambda closed: repo.settle_job(closed.job_id),
    )


def test_a_permanent_failure_dies_on_the_first_try() -> None:
    """`Permanent` 1회 → `FAILED`. 순번과 무관."""
    repo = CountingRepo()
    _cycle(repo, Permanent("400 — 요청이 틀렸다"))

    assert repo.status is RunStatus.FAILED, "영구 실패가 대기열로 돌아갔다 — 영원히 재시도된다"
    assert repo.attempt_seq == 1


def test_a_server_error_stops_at_the_limit() -> None:
    """5xx 를 `max_attempt` 회 → 마지막에 `FAILED`. **무한 재시도가 없음.**"""
    repo = CountingRepo(max_attempt=3)
    for _ in range(3):
        _cycle(repo, RuntimeError("500 Internal Server Error"))

    assert repo.status is RunStatus.FAILED
    assert repo.attempt_seq == 3
    #: 시도가 행이라 사유가 «전부» 남는다 — 카운터 모델이면 마지막 하나였다.
    assert len(repo.reasons) == 3


def test_a_server_error_under_the_limit_stays_in_the_queue() -> None:
    """`max_attempt - 1` 회는 다음 시도 행이 열림 — 아직 기회가 남음."""
    repo = CountingRepo(max_attempt=3)
    for _ in range(2):
        _cycle(repo, RuntimeError("500 Internal Server Error"))

    assert repo.status is RunStatus.REQUESTED
    assert repo.attempt_seq == 3, "닫힌 시도 다음 순번의 행이 안 열렸다"
    assert not repo.settled_jobs, "확정 전인데 Job 을 닫으려 했다"


def test_a_transient_signal_never_counts() -> None:
    """`Transient` 100회에도 시도 행이 그대로.

    컴포넌트가 오래 안 떠 있다는 이유로 run 이 격리되면 안 됨 — run 에는 잘못이 없음.
    """
    repo = CountingRepo()
    for _ in range(100):
        _cycle(repo, Overloaded(retry_after=5.0))

    assert repo.attempt_seq == 1
    assert repo.status is RunStatus.REQUESTED
    assert not repo.reasons, "일시적 신호에 사유를 남겼다 — 시도한 적이 없다"
    assert not repo.settled_jobs, "일시적 신호에 Job 을 닫았다"


def test_a_late_signal_does_not_overwrite_a_closed_attempt() -> None:
    """이미 끝난 시도에 온 실패 신호는 0행 — 결과를 덮지 않는다."""
    repo = CountingRepo(max_attempt=1)
    _cycle(repo, RuntimeError("500"))
    assert repo.status is RunStatus.FAILED

    #: 같은 신호가 또 온다 — 컨테이너 재시도. 아무것도 안 바뀌어야 한다.
    confirmed = repo.fail("018f-run", status_msg="늦은 신호", max_attempt=1)
    assert confirmed is False
    assert len(repo.reasons) == 1, "닫힌 시도에 사유를 또 얹었다"
