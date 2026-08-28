"""Job 은 «네» 경로 전부에서 닫힘 (`OR-101` · `OR-103`)

재현된 결함 — `stages/runner._apply()` 의 실패 확정 경로에 `settle_job()` 이 없어서:

    run=FAILED (확정=True) · job=RUNNING     ← 영원히 RUNNING

**이 실패는 조용하다.** 화면은 멀쩡하고, 「끝났는지」를 묻는 쪽만 영원히 기다림.

run 이 terminal 이 되는 자리는 넷:

    ① 콜백 성공            api.callback → _advance → settle_job
    ② 콜백 실패 확정        api.callback → settle_job
    ③ 제출 중 확정 실패     stages/runner._apply → settle_job     ← 없었던 자리
    ④ 타임아웃 스윕         stages/external.run_sweep → settle_job

여기에 대상 0건 Job(`OR-103`)이 붙는다 — run 이 «하나도 안 생기는» 다섯째 경로.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ardp.app.orchestrator.adapters.component import Permanent  # noqa: E402
from ardp.app.orchestrator.stages import external  # noqa: E402
from ardp.app.orchestrator.stages.runner import run_stage  # noqa: E402
from ardp.app.orchestrator.stages.table import stage_of  # noqa: E402
from ardp.app.orchestrator.state import (  # noqa: E402
    JobStatus,
    PipelineRun,
    RunStatus,
    RunType,
)

JOB = 12


class JobRepo:
    """Job 과 run 의 «상태만» 흉내. 조건부 UPDATE 의 의미를 그대로 구현.

    - `settle_job` 은 열린 run 이 없을 때만 1행 (`RUNNING` 에서만)
    - `abort_job` 도 `RUNNING` 에서만 1행
    - 둘 다 두 번 불러도 두 번째는 0행 — 그래서 「두 콜백이 동시에」가 안전
    """

    def __init__(self, *, open_runs: int = 0, status: JobStatus = JobStatus.RUNNING) -> None:
        self.job_status = status
        self.job_error: str | None = None
        self.open_runs = open_runs
        self.events: list[str] = []
        self.settle_calls = 0

    # ── run ──────────────────────────────────────────────────────────

    def release(self, run_id: str) -> None:
        pass

    def fail(self, run_id: str, *, error: str, max_attempt: int, permanent: bool = False) -> bool:
        confirmed = permanent or max_attempt <= 1
        if confirmed:
            self.open_runs = max(0, self.open_runs - 1)
        return confirmed

    def record(self, event) -> None:
        self.events.append(event.status.value)

    # ── job ──────────────────────────────────────────────────────────

    def settle_job(self, job_id: int) -> bool:
        self.settle_calls += 1
        if self.job_status is not JobStatus.RUNNING or self.open_runs > 0:
            return False  # 조건부 UPDATE 가 0행인 자리
        self.job_status = JobStatus.DONE
        return True

    def abort_job(self, job_id: int, reason: str) -> bool:
        if self.job_status is not JobStatus.RUNNING:
            return False
        self.job_status = JobStatus.FAILED
        self.job_error = reason
        return True

    def commit(self) -> None:
        pass

    def rollback(self) -> None:  # pragma: no cover
        raise AssertionError("되돌릴 일이 없어야 한다")


def _run(status: RunStatus = RunStatus.REQUESTED) -> PipelineRun:
    return PipelineRun(
        run_id="018f-run",
        job_id=JOB,
        component_id="ardp-extractor",
        run="main",
        status=status,
        run_type=RunType.ONE_FILE,
        input_uri="s3://ardp/job/12/ardp-connector/x/a.pdf",
        output_uri="s3://ardp/job/12/ardp-extractor/018f-run/",
    )


def _submit(repo: JobRepo, outcome, *, max_attempt: int = 1) -> None:
    """제출 주기 1회 — 경로 ③."""
    run = _run()
    run_stage(
        stage_of("ardp-extractor", "main"),
        repo,
        lambda batch: [(run, outcome)],
        run_ref="manual",
        limit=10,
        stale_claim_minutes=30,
        max_attempt=max_attempt,
        batch=[run],
    )


# ── 경로 ③ — 제출 중 확정 실패 ───────────────────────────────────────


def test_a_permanent_failure_while_submitting_closes_the_job() -> None:
    """**이것이 없던 자리다.** run 은 FAILED 인데 Job 이 영원히 RUNNING 이었음."""
    repo = JobRepo(open_runs=1)
    _submit(repo, Permanent("404 — 모르는 모듈"))

    assert repo.job_status is JobStatus.DONE, "제출 중 확정 실패인데 Job 이 안 닫혔다 (OR-101)"
    assert repo.events == ["FAILED"]


def test_the_last_open_run_is_what_closes_the_job() -> None:
    """아직 열린 run 이 남아 있으면 Job 은 `RUNNING` 유지.

    `settle_job` 을 «부르는 것»과 «닫히는 것»은 다름 — 조건부 UPDATE 가 판정한다.
    """
    repo = JobRepo(open_runs=3)
    _submit(repo, Permanent("404 — 모르는 모듈"))

    assert repo.settle_calls == 1, "확정됐는데 settle_job 을 안 불렀다"
    assert repo.job_status is JobStatus.RUNNING, "열린 run 이 남았는데 Job 을 닫았다"


def test_an_unconfirmed_failure_does_not_close_the_job() -> None:
    """한계 «안»의 실패는 `REQUESTED` 로 돌아감 — Job 은 아직 안 끝났다."""
    repo = JobRepo(open_runs=1)
    _submit(repo, RuntimeError("500 Internal Server Error"), max_attempt=3)

    assert repo.settle_calls == 0, "확정되지도 않았는데 Job 을 닫으려 했다"
    assert repo.job_status is JobStatus.RUNNING


def test_a_transient_signal_does_not_close_the_job() -> None:
    """일시적 신호에는 아무 일도 안 일어남 — 실패도 아니고 Job 도 안 닫힘."""
    from ardp.app.orchestrator.adapters.component import Overloaded

    repo = JobRepo(open_runs=1)
    _submit(repo, Overloaded(retry_after=5.0))

    assert repo.settle_calls == 0
    assert repo.job_status is JobStatus.RUNNING


# ── 호출 지점이 흩어지지 않았는가 ────────────────────────────────────


def test_the_job_is_closed_from_exactly_four_places() -> None:
    """`settle_job()` 호출이 **네 경로**에만 있음.

    경로마다 흩뿌리면 다섯 번째 경로가 생겼을 때 아무도 모른다 — 그것이
    이 결함이 처음 생긴 방식이다. 정의 1 + 호출 4 를 넘으면 여기서 걸린다.
    """
    #: **문자열이 아니라 «호출»을 센다.** 주석·docstring 이 이름을 언급하는 것과
    #: 실제로 부르는 것은 다른 사건이고, 문자열로 세면 설명 한 줄이 검사를 흔든다.
    import ast

    module = Path(__file__).resolve().parents[1] / "src" / "ardp" / "app" / "orchestrator"
    sites: list[str] = []
    for source in module.rglob("*.py"):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "settle_job"
            ):
                sites.append(f"{source.name}:{node.lineno}")

    #: 콜백 성공 · 콜백 실패 확정 · 제출 중 확정 실패 · 타임아웃 스윕.
    assert len(sites) == 4, (
        f"settle_job 호출이 4곳이 아니다 — {sorted(sites)}. "
        "확정되는 자리에만 둔다. 흩뿌리면 다섯 번째 경로가 생겨도 아무도 모른다"
    )


def test_every_terminal_path_reaches_settle_job() -> None:
    """네 경로가 «각각» `settle_job` 에 닿는지 파일 단위로 확인.

    호출 «수»만 세면 한 파일에 두 번 있고 다른 파일에 없어도 통과한다.
    """
    module = Path(__file__).resolve().parents[1] / "src" / "ardp" / "app" / "orchestrator"
    where = {
        "제출 중 확정 실패": module / "stages" / "runner.py",
        "타임아웃 스윕": module / "stages" / "external.py",
        "콜백": module / "api.py",
    }
    missing = [
        name
        for name, path in where.items()
        if "settle_job(" not in path.read_text(encoding="utf-8")
    ]
    assert not missing, f"Job 이 안 닫히는 경로가 있다: {missing} (OR-101)"


# ── 다섯째 — 대상 0건 Job (`OR-103`) ────────────────────────────────


class EmptyJobRepo(JobRepo):
    """`job_file` 이 0건인 Job. `plan_job()` 이 run 을 하나도 안 만듦."""

    def __init__(self) -> None:
        super().__init__(open_runs=0)
        self.planned = 0

    def jobs_to_plan(self, *, limit: int) -> list[int]:
        #: 조건이 「RUNNING + run 0건」이라, 닫히지 않으면 영구 후보로 남음.
        return [JOB] if self.job_status is JobStatus.RUNNING else []

    def job_files(self, job_id: int) -> list:
        return []


def test_a_job_with_no_targets_is_closed_loudly() -> None:
    """대상이 0건이면 `FAILED` 로 닫고 사유를 남김.

    재현된 결함 — 안 닫으면 센서가 30초마다 빈 런을 띄움:

        1회차: run 0건 생성 · 센서가 또 뜨나 = True
        3회차: run 0건 생성 · 센서가 또 뜨나 = True
    """
    repo = EmptyJobRepo()

    #: `start_jobs()` 는 설정과 연결을 스스로 열므로, 그 안의 판정만 그대로 재현.
    made = external.plan_job(repo, _settings(), JOB)
    if made == 0:
        repo.abort_job(JOB, "대상 파일이 없음 — job_file 이 0건")

    assert repo.job_status is JobStatus.FAILED, "대상 0건 Job 이 안 닫혔다 (OR-103)"
    assert repo.job_error and "대상 파일이 없" in repo.job_error, "사유가 안 남았다"
    assert repo.jobs_to_plan(limit=1) == [], "닫혔는데 아직 시작 후보로 남아 있다"


def test_start_jobs_aborts_the_empty_job() -> None:
    """`start_jobs()` 본문이 실제로 `abort_job` 을 부르는가 — 판정만 흉내내면
    「테스트는 닫는데 코드는 안 닫는」 상태가 초록으로 보인다."""
    import inspect

    source = inspect.getsource(external.start_jobs)
    assert "abort_job(" in source, "start_jobs() 가 빈 Job 을 안 닫는다 (OR-103)"


def _settings():
    """`plan_job()` 이 읽는 값만 담은 최소 설정. `.env` 없이 도는 것이 목적."""
    from ardp.app.orchestrator.settings import OrchestratorSettings

    return OrchestratorSettings(
        pg_dsn="postgresql://x/x",
        orchestrator_callback_url="http://orchestrator:3071",
        callback_secret="test-secret",
        s3_filer_url="http://seaweedfs:8888/buckets",
    )
