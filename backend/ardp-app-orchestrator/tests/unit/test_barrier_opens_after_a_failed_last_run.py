"""배리어는 마지막으로 끝난 run 이 실패여도 열린다.

재현된 결함: run 이 `FAILED` 로 확정되는 세 경로(콜백 · 타임아웃 회수 · 제출 중
영구 실패)가 `settle_job` 만 부르고 배리어를 시도하지 않았다. 실패는 재시도로
늦게 끝나므로 실패가 섞인 Job 은 거의 항상 실패가 마지막이고, 그러면

    extractor 5건 중 4건 COMPLETED · 1건 FAILED(마지막)
    → domain-agent run 이 생기지 않은 채 Job 이 DONE

이제 terminal 이 되는 모든 경로가 `external.close_run` 하나를 지난다. 이 파일은
그 함수를 가짜 저장소로 확인한다. 실제 SQL(잠금 · 집계)은 통합 테스트가 본다.
"""

from __future__ import annotations

from typing import Any

from orchestrator.adapters.transitions import ModuleRef
from orchestrator.settings import OrchestratorSettings
from orchestrator.stages import external
from orchestrator.state import JobStatus, Run, RunStatus, RunType

JOB = 42

#: 카탈로그 흉내. `(component_nm, module_nm)` → module_id.
_CATALOG = {
    ("ardp-connector", "main"): (3, 3),
    ("ardp-extractor", "main"): (4, 4),
    ("ardp-domain-agent", "main"): (5, 5),
    ("ardp-packager", "main"): (6, 6),
    ("ardp-connector", "deliver"): (7, 3),
}


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        s3_filer_url="http://filer.test/buckets",
        _env_file=None,
    )


class BarrierRepo:
    """배리어 판정에 필요한 것만 흉내. 집계 값은 테스트가 정한다."""

    def __init__(self, *, open_left: int, completed: int) -> None:
        self.open_left = open_left
        self.completed = completed
        self.job_status = JobStatus.RUNNING
        self.job_status_msg: str | None = None
        self.locked: list[tuple[int, int]] = []
        self.opened: list[dict[str, Any]] = []
        self.settle_calls = 0

    def module(self, component_nm: str, module_nm: str) -> ModuleRef | None:
        found = _CATALOG.get((component_nm, module_nm))
        if found is None:
            return None
        module_id, component_id = found
        return ModuleRef(
            module_id=module_id,
            module_nm=module_nm,
            component_id=component_id,
            component_nm=component_nm,
        )

    def lock_stage(self, job_id: int, module_id: int) -> None:
        self.locked.append((job_id, module_id))

    def open_in_stage(self, job_id: int, module_id: int) -> int:
        return self.open_left

    def completed_in_stage(self, job_id: int, module_id: int) -> int:
        return self.completed

    def destination_of(self, job_id: int) -> None:
        return None

    def open_run(self, **kwargs: Any) -> bool:
        self.opened.append(kwargs)
        self.open_left += 1
        return True

    def abort_job(self, job_id: int, reason: str) -> bool:
        if self.job_status is not JobStatus.RUNNING:
            return False
        self.job_status = JobStatus.FAILED
        self.job_status_msg = reason
        return True

    def settle_job(self, job_id: int) -> bool:
        self.settle_calls += 1
        if self.job_status is not JobStatus.RUNNING or self.open_left > 0:
            return False
        self.job_status = JobStatus.DONE
        return True


def _run(
    component_nm: str, module_nm: str, *, status: RunStatus, output_uri: str | None = None
) -> Run:
    module_id, component_id = _CATALOG[(component_nm, module_nm)]
    return Run(
        run_id="018f-run",
        job_id=JOB,
        module_id=module_id,
        status=status,
        run_type=RunType.ONE_FILE,
        input_uri=f"s3://ardp/job/{JOB}/{component_id}/x/a.pdf",
        output_uri=output_uri,
        component_id=component_id,
        component_nm=component_nm,
        module_nm=module_nm,
    )


# ── 실패가 마지막일 때 ────────────────────────────────────────────────


def test_a_failed_last_run_opens_the_barrier_when_siblings_succeeded() -> None:
    """형제 4건이 성공했고 마지막 1건이 실패로 확정됐다. 그래도 domain-agent 가 열린다."""
    repo = BarrierRepo(open_left=0, completed=4)
    run = _run("ardp-extractor", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.locked == [(JOB, 4)], "판정 전에 단계를 잠가야 한다"
    (opened,) = repo.opened
    assert opened["module_id"] == 5
    assert opened["run_type"] == RunType.N_FILE
    assert opened["input_uri"] == f"s3://ardp/job/{JOB}/"
    assert repo.settle_calls == 1
    assert repo.job_status is JobStatus.RUNNING, "다음 단계 run 이 열렸으니 Job 은 아직이다"


def test_a_failed_run_with_siblings_still_open_does_nothing() -> None:
    """아직 열린 형제가 있다. 마지막으로 끝나는 run 이 이 자리를 맡는다."""
    repo = BarrierRepo(open_left=2, completed=1)
    run = _run("ardp-extractor", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.opened == []
    assert repo.job_status is JobStatus.RUNNING
    assert repo.settle_calls == 1, "부르되 조건부 UPDATE 가 0행이어야 한다"


def test_a_stage_where_everything_failed_closes_the_job_with_a_reason() -> None:
    """성공이 0건이면 빈 프리픽스로 다음 단계를 열지 않는다. 조용히 DONE 도 아니다."""
    repo = BarrierRepo(open_left=0, completed=0)
    run = _run("ardp-extractor", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.opened == []
    assert repo.job_status is JobStatus.FAILED
    assert repo.job_status_msg and "전부 실패" in repo.job_status_msg


def test_a_failed_run_before_a_one_file_stage_opens_nothing() -> None:
    """다음 단계가 1-file 이면 실패한 run 의 산출물이 없어 열 것이 없다. 잠그지도 않는다."""
    repo = BarrierRepo(open_left=0, completed=0)
    run = _run("ardp-connector", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.locked == []
    assert repo.opened == []
    assert repo.settle_calls == 1


# ── 성공은 전과 같다 ──────────────────────────────────────────────────


def test_a_completed_run_still_opens_the_next_one_file_stage() -> None:
    repo = BarrierRepo(open_left=0, completed=1)
    run = _run(
        "ardp-connector",
        "main",
        status=RunStatus.COMPLETED,
        output_uri=f"s3://ardp/job/{JOB}/3/x/a.pdf",
    )

    external.close_run(repo, _settings(), run, completed=True)

    (opened,) = repo.opened
    assert opened["module_id"] == 4
    assert opened["input_uri"] == f"s3://ardp/job/{JOB}/3/x/a.pdf"
    assert repo.settle_calls == 1


def test_a_completed_last_run_opens_the_barrier_as_before() -> None:
    repo = BarrierRepo(open_left=0, completed=5)
    run = _run(
        "ardp-extractor",
        "main",
        status=RunStatus.COMPLETED,
        output_uri=f"s3://ardp/job/{JOB}/4/x/a.json",
    )

    external.close_run(repo, _settings(), run, completed=True)

    (opened,) = repo.opened
    assert opened["module_id"] == 5
    assert repo.job_status is JobStatus.RUNNING
