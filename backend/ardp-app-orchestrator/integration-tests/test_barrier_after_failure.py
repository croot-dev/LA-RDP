"""배리어 판정을 실제 Postgres 로 확인한다. 잠금과 집계는 SQL 이라 가짜로는 못 본다.

시나리오는 extractor 2건 중 1건 성공 · 1건 실패이고, 실패가 마지막으로 끝난다.
실패는 재시도로 늦게 끝나므로 실제 운영에서 이 순서가 정상 경로다.
"""

from __future__ import annotations

from ardp_app_orchestrator import identity
from ardp_app_orchestrator.adapters.transitions import Transitions
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages import external
from ardp_app_orchestrator.state import JobStatus, RunStatus, RunType


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


def _running_extractor_runs(repo: Transitions, job_id: int, names: list[str]) -> list[str]:
    """extractor 단계의 run 을 RUNNING 으로 놓는다. 컨테이너가 처리 중인 상태다."""
    extractor = repo.module("ardp-extractor", "main")
    assert extractor is not None
    run_ids = []
    for name in names:
        input_uri = f"s3://ardp/job/{job_id}/3/{name}/{name}.pdf"
        run_id = identity.run_id(job_id, extractor.module_id, None, input_uri)
        assert repo.open_run(
            run_id=run_id,
            job_id=job_id,
            module_id=extractor.module_id,
            run_type=RunType.ONE_FILE,
            input_uri=input_uri,
            status=RunStatus.RUNNING,
        )
        run_ids.append(run_id)
    return run_ids


def _domain_agent_runs(repo: Transitions, job_id: int) -> int:
    domain = repo.module("ardp-domain-agent", "semantic_analysis")
    assert domain is not None
    return repo.open_in_stage(job_id, domain.module_id)


def test_a_failed_last_run_still_opens_the_next_stage(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="배리어", parameters={})
    assert repo.start_job(job_id)
    ok, bad = _running_extractor_runs(repo, job_id, ["a", "b"])

    # 성공 콜백이 먼저 온다. 형제가 아직 열려 있어 배리어는 열리지 않는다.
    outcome, settled = repo.settle(
        ok, completed=True, output_uri=f"s3://ardp/job/{job_id}/4/{ok}/a.json", max_attempt=3
    )
    assert outcome == "completed" and settled is not None
    external.close_run(repo, settings, settled, completed=True)
    assert _domain_agent_runs(repo, job_id) == 0

    # 실패가 마지막으로 끝난다. 확정이라 재시도 행이 없다.
    outcome, settled = repo.settle(bad, completed=False, status_msg="파싱 실패", max_attempt=1)
    assert outcome == "failed" and settled is not None
    assert settled.status is RunStatus.FAILED
    external.close_run(repo, settings, settled, completed=False)
    db.commit()

    assert _domain_agent_runs(repo, job_id) == 1, "실패가 마지막이면 아무도 배리어를 안 열었다"
    job = repo.job(job_id)
    assert job is not None and job.status is JobStatus.RUNNING


def test_a_stage_where_every_run_failed_closes_the_job(db, postgres_dsn) -> None:
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="전부 실패", parameters={})
    assert repo.start_job(job_id)
    (only,) = _running_extractor_runs(repo, job_id, ["a"])

    _, settled = repo.settle(only, completed=False, status_msg="파싱 실패", max_attempt=1)
    assert settled is not None and settled.status is RunStatus.FAILED
    external.close_run(repo, settings, settled, completed=False)
    db.commit()

    assert _domain_agent_runs(repo, job_id) == 0
    job = repo.job(job_id)
    assert job is not None
    assert job.status is JobStatus.FAILED
    assert job.status_msg and "전부 실패" in job.status_msg


def test_an_unconfirmed_failure_leaves_the_barrier_alone(db, postgres_dsn) -> None:
    """한계 안의 실패는 새 시도 행이 열려 있다. 배리어도 Job 종료도 일어나지 않는다."""
    repo = Transitions(db)
    settings = _settings(postgres_dsn)
    job_id = repo.create_job(title="재시도", parameters={})
    assert repo.start_job(job_id)
    (only,) = _running_extractor_runs(repo, job_id, ["a"])

    _, settled = repo.settle(only, completed=False, status_msg="일시 오류", max_attempt=3)
    assert settled is not None and settled.status is RunStatus.REQUESTED
    external.close_run(repo, settings, settled, completed=False)
    db.commit()

    assert _domain_agent_runs(repo, job_id) == 0
    job = repo.job(job_id)
    assert job is not None and job.status is JobStatus.RUNNING
