"""Job 은 네 경로 전부에서 닫힌다 (`OR-101` · `OR-103`)

재현된 결함: `stages/runner._apply()` 의 실패 확정 경로에 `settle_job()` 이 없어서

    run=FAILED (확정=True) · job=RUNNING     ← 영원히 RUNNING

이 실패는 조용하다. 화면은 멀쩡하고, 끝났는지를 묻는 쪽만 영원히 기다린다.

run 이 terminal 이 되는 자리는 넷이고, 전부 `external.close_run` 하나를 지난다.

    ① 콜백 성공            api.callback → close_run
    ② 콜백 실패 확정        api.callback → close_run
    ③ 제출 중 확정 실패     stages/runner._apply → on_closed → close_run
    ④ 타임아웃 스윕         stages/external.run_sweep → close_run

`settle_job` 호출은 `close_run` 안 한 곳뿐이다. 경로마다 흩뿌리면 다섯 번째 경로가
생겼을 때 아무도 모른다. 그것이 이 결함이 처음 생긴 방식이고, 배리어를 빠뜨린
두 번째 결함도 같은 방식이었다 (`test_barrier_opens_after_a_failed_last_run.py`).

여기에 대상 0건 Job(`OR-103`)이 붙는다. run 이 하나도 안 생기는 다섯째 경로다.
"""

from __future__ import annotations

from pathlib import Path

from ardp_app_orchestrator.adapters.component import Permanent  # noqa: E402
from ardp_app_orchestrator.stages import external  # noqa: E402
from ardp_app_orchestrator.stages.runner import run_stage  # noqa: E402
from ardp_app_orchestrator.stages.table import stage_of  # noqa: E402
from ardp_app_orchestrator.state import (  # noqa: E402
    JobStatus,
    Run,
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
        self.job_status_msg: str | None = None
        self.open_runs = open_runs
        self.settle_calls = 0

    # ── run ──────────────────────────────────────────────────────────

    def release(self, run_id: str, *, attempt_seq: int | None = None) -> None:
        pass

    def fail(
        self,
        run_id: str,
        *,
        status_msg: str,
        max_attempt: int,
        permanent: bool = False,
        attempt_seq: int | None = None,
    ) -> bool:
        confirmed = permanent or max_attempt <= 1
        if confirmed:
            self.open_runs = max(0, self.open_runs - 1)
        return confirmed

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
        self.job_status_msg = reason
        return True

    def commit(self) -> None:
        pass

    def rollback(self) -> None:  # pragma: no cover
        raise AssertionError("되돌릴 일이 없어야 한다")


def _run(status: RunStatus = RunStatus.REQUESTED) -> Run:
    return Run(
        run_id="018f-run",
        job_id=JOB,
        module_id=3,
        status=status,
        run_type=RunType.ONE_FILE,
        input_uri="s3://ardp/job/12/3/x/result.json",
        component_id=5,
        component_nm="ardp-extractor",
        module_nm="main",
    )


def _submit(repo: JobRepo, outcome, *, max_attempt: int = 1) -> None:
    """제출 주기 1회 — 경로 ③."""
    run = _run()
    run_stage(
        stage_of("ardp-extractor", "main"),
        repo,
        lambda batch: [(run, outcome)],
        limit=10,
        stale_claim_minutes=30,
        max_attempt=max_attempt,
        batch=[run],
        #: 운영은 `external.close_run` 을 넘긴다. 여기서는 Job 종료만 본다.
        on_closed=lambda closed: repo.settle_job(closed.job_id),
    )


# ── 경로 ③ — 제출 중 확정 실패 ───────────────────────────────────────


def test_a_permanent_failure_while_submitting_closes_the_job() -> None:
    """**이것이 없던 자리다.** run 은 FAILED 인데 Job 이 영원히 RUNNING 이었음."""
    repo = JobRepo(open_runs=1)
    _submit(repo, Permanent("404 — 모르는 모듈"))

    assert repo.job_status is JobStatus.DONE, "제출 중 확정 실패인데 Job 이 안 닫혔다 (OR-101)"


def test_the_last_open_run_is_what_closes_the_job() -> None:
    """아직 열린 run 이 남아 있으면 Job 은 `RUNNING` 유지.

    `settle_job` 을 «부르는 것»과 «닫히는 것»은 다름 — 조건부 UPDATE 가 판정한다.
    """
    repo = JobRepo(open_runs=3)
    _submit(repo, Permanent("404 — 모르는 모듈"))

    assert repo.settle_calls == 1, "확정됐는데 settle_job 을 안 불렀다"
    assert repo.job_status is JobStatus.RUNNING, "열린 run 이 남았는데 Job 을 닫았다"


def test_an_unconfirmed_failure_does_not_close_the_job() -> None:
    """한계 «안»의 실패는 다음 시도 행이 열림 — Job 은 아직 안 끝났다."""
    repo = JobRepo(open_runs=1)
    _submit(repo, RuntimeError("500 Internal Server Error"), max_attempt=3)

    assert repo.settle_calls == 0, "확정되지도 않았는데 Job 을 닫으려 했다"
    assert repo.job_status is JobStatus.RUNNING


def test_a_transient_signal_does_not_close_the_job() -> None:
    """일시적 신호에는 아무 일도 안 일어남 — 실패도 아니고 Job 도 안 닫힘."""
    from ardp_app_orchestrator.adapters.component import Overloaded

    repo = JobRepo(open_runs=1)
    _submit(repo, Overloaded(retry_after=5.0))

    assert repo.settle_calls == 0
    assert repo.job_status is JobStatus.RUNNING


# ── 호출 지점이 흩어지지 않았는가 ────────────────────────────────────


def test_the_job_is_closed_from_exactly_one_place() -> None:
    """`settle_job()` 호출이 `external.close_run` 한 곳에만 있다.

    경로마다 흩뿌리면 다섯 번째 경로가 생겼을 때 아무도 모른다. 그것이
    이 결함이 처음 생긴 방식이고, 배리어를 빠뜨린 결함도 같은 방식이었다.
    """
    #: 문자열이 아니라 호출을 센다. 주석과 docstring 이 이름을 언급하는 것과
    #: 실제로 부르는 것은 다른 사건이고, 문자열로 세면 설명 한 줄이 검사를 흔든다.
    import ast

    module = Path(__file__).resolve().parents[2] / "src"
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

    assert len(sites) == 1 and sites[0].startswith("external.py"), (
        f"settle_job 호출이 external.close_run 한 곳이 아니다: {sorted(sites)}. "
        "terminal 이 되는 경로는 전부 close_run 을 지난다"
    )


def test_every_terminal_path_reaches_close_run() -> None:
    """네 경로가 각각 `close_run` 에 닿는지 파일 단위로 확인한다.

    호출 수만 세면 한 파일에 두 번 있고 다른 파일에 없어도 통과한다.
    """
    module = Path(__file__).resolve().parents[2] / "src"
    where = {
        "콜백": (module / "api.py", "close_run("),
        "타임아웃 스윕": (
            module / "stages" / "external.py",
            "close_run(repo, settings, run, completed=False)",
        ),
        "제출 중 확정 실패 (러너)": (module / "stages" / "runner.py", "on_closed(run)"),
        "제출 중 확정 실패 (배선)": (
            module / "stages" / "external.py",
            "on_closed=lambda run: close_run(",
        ),
    }
    missing = [
        name
        for name, (path, needle) in where.items()
        if needle not in path.read_text(encoding="utf-8")
    ]
    assert not missing, f"Job 이 안 닫히는 경로가 있다: {missing} (OR-101)"


# ── 다섯째 — 대상 0건 Job (`OR-103`) ────────────────────────────────


def test_start_jobs_aborts_the_job_with_no_runs() -> None:
    """`start_jobs()` 본문이 실제로 `abort_job` 을 부르는가.

    새 모델에서 「대상 0건」= **RUNNING 인데 run 행이 하나도 없는 Job** —
    Job 생성이 1단계 run 을 `REGISTERED` 로 같이 등록하므로, 행이 없다는 것은
    파일 없이 만들어 시작까지 누른 것이다. 닫지 않으면 영구 후보로 남는다.
    """
    import inspect

    source = inspect.getsource(external.start_jobs)
    assert "abort_job(" in source, "start_jobs() 가 빈 Job 을 안 닫는다 (OR-103)"
    assert "jobs_without_runs(" in source, "빈 Job 을 찾는 질의가 없다"


def test_the_empty_job_leaves_a_reason() -> None:
    """닫을 때 사유(`status_msg`)가 남는가 — 없으면 사용자는 다시 누른다."""
    repo = JobRepo(open_runs=0)
    repo.abort_job(JOB, "대상 파일이 없음 — 등록된 run 이 0건")

    assert repo.job_status is JobStatus.FAILED
    assert repo.job_status_msg and "대상 파일이 없" in repo.job_status_msg
    #: 조건부 UPDATE — 이미 닫힌 Job 을 또 닫지 않는다.
    assert repo.abort_job(JOB, "또") is False
