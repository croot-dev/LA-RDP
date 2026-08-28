"""「나쁜 순간」을 실패로 세지 않음

- 429(바쁘다) · 연결 거부(없다) · health 비정상 = 「지금은 안 된다」이지 「고장」 아님
- 안 가르면 컴포넌트가 90초만 안 떠도 (센서 30초 × 재시도 한계 3회)
  그 배치의 run 이 영구 `FAILED` 로 격리. run 에는 아무 잘못 없는데도
- 행이 `REQUESTED` 그대로 남으므로 **되돌릴 것 없음.** `Transient` 는 선점만 해제
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ardp.app.orchestrator.adapters.component import (  # noqa: E402
    ComponentUnreachable,
    Overloaded,
)
from ardp.app.orchestrator.stages.runner import run_stage  # noqa: E402
from ardp.app.orchestrator.stages.table import stage_of  # noqa: E402
from ardp.app.orchestrator.state import (  # noqa: E402
    PipelineRun,
    RunStatus,
    RunType,
)


class SpyRepo:
    """`Transitions` 의 «규약»만 흉내. SQL 은 계약 테스트가 봄."""

    def __init__(self) -> None:
        self.released: list[str] = []
        self.failed: list[tuple[str, str]] = []
        self.committed = 0
        self.events: list[str] = []
        #: `settle_job` 을 부른 Job — run 이 terminal 이 되면 Job 도 닫혀야 함 (`OR-101`).
        self.settled_jobs: list[int] = []
        self.permanent: list[bool] = []

    def release(self, run_id: str) -> None:
        self.released.append(run_id)

    def fail(self, run_id: str, *, error: str, max_attempt: int, permanent: bool = False) -> bool:
        self.failed.append((run_id, error))
        self.permanent.append(permanent)
        return True  # 확정됐다고 답한다 — 이벤트가 남는지 보려고

    def settle_job(self, job_id: int) -> bool:
        self.settled_jobs.append(job_id)
        return True

    def record(self, event) -> None:
        self.events.append(event.status.value)

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:  # pragma: no cover — 여기서는 미사용
        raise AssertionError("되돌릴 일이 없어야 한다")


def _run() -> PipelineRun:
    return PipelineRun(
        run_id="018f-run",
        job_id=12,
        component_id="ardp-extractor",
        status=RunStatus.REQUESTED,
        run="main",
        run_type=RunType.ONE_FILE,
        input_uri="s3://ardp/job/12/ardp-connector/x/a.pdf",
        output_uri="s3://ardp/job/12/ardp-extractor/018f-run/",
    )


def _drive(outcome) -> SpyRepo:
    repo = SpyRepo()
    run = _run()
    run_stage(
        stage_of("ardp-extractor", "main"),
        repo,
        lambda batch: [(run, outcome)],
        run_ref="manual",
        limit=10,
        stale_claim_minutes=30,
        max_attempt=3,
        batch=[run],
    )
    return repo


@pytest.mark.parametrize(
    "transient",
    [
        Overloaded(retry_after=5.0),
        ComponentUnreachable("연결이 거부됐다"),
        ComponentUnreachable("health 가 503 — 지금은 받을 수 없다"),
    ],
    ids=["429", "연결거부", "health비정상"],
)
def test_a_transient_signal_only_releases_the_claim(transient) -> None:
    """선점만 해제. 실패로 세지 않고, 되돌릴 것도 없음."""
    repo = _drive(transient)

    assert repo.released == ["018f-run"]
    assert not repo.failed, "일시적 신호를 실패로 셌다 — 90초 순단에 run 이 죽는다"
    assert not repo.events, "일시적 신호에 계보를 남겼다 — 아무 일도 안 일어났다"


@pytest.mark.parametrize(
    "broken",
    [RuntimeError("500 Internal Server Error"), ValueError("400 Bad Request")],
    ids=["5xx", "4xx"],
)
def test_a_real_failure_is_still_counted(broken) -> None:
    """5xx·4xx 는 여전히 실패 — 「있는데 깨졌다」와 「지금 없다」는 다른 사건."""
    repo = _drive(broken)

    assert not repo.released, "고장을 일시적 신호로 다뤘다"
    assert len(repo.failed) == 1
    assert repo.events == ["FAILED"], "확정된 실패인데 계보에 안 남았다"
    #: 확정된 순간 Job 도 닫힐 수 있어야 함 — 마지막 run 이면 여기가 Job 의 끝 (`OR-101`).
    assert repo.settled_jobs == [12], "제출 중 확정 실패인데 Job 이 안 닫혔다 (OR-101)"


def test_sending_successfully_only_commits() -> None:
    """보냈으면 끝 — 전진은 콜백의 일."""
    repo = _drive(None)

    assert not repo.released and not repo.failed
    assert repo.committed == 1
    #: `mark_running()` 이 STARTED 를 남기지만 그건 `work` 안에서 일어남.
    #: 여기 `work` 는 흉내이므로 계보가 비어 있는 것이 맞음.
    assert not repo.events


def test_the_result_line_counts_a_send_as_success() -> None:
    """성적표가 거짓말하지 않음.

    보낸 것을 `skipped` 로 세면 운영자가 `ok=0` 을 보고 「아무것도 안 됐다」로 읽음.
    이 리포에서 실제로 있었던 사고.
    """
    repo = SpyRepo()
    run = _run()
    result = run_stage(
        stage_of("ardp-extractor", "main"),
        repo,
        lambda batch: [(run, None)],
        run_ref="manual",
        limit=10,
        stale_claim_minutes=30,
        max_attempt=3,
        batch=[run],
    )

    assert (result.claimed, result.succeeded, result.skipped) == (1, 1, 0)
