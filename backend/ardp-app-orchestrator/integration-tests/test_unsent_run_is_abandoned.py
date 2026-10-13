"""담당에 닿지 않아 한 번도 못 나간 run 은 시간이 지나면 접힌다 (`abandon_unsent`).

연결 거부는 `Transient` 라 시도로 안 센다. 그것만 있으면 컴포넌트가 영영 안 뜰 때
run 은 `REQUESTED`, Job 은 `RUNNING` 으로 영원히 남고 화면은 폴링을 멈추지 않는다.

    ① 오래 못 나간 run → FAILED 로 접고 Job 도 닫힌다
    ② 막 들어온 run 은 안 건드린다 — 컨테이너 교체 한 번에 대기열이 격리되면 안 된다
    ③ 보류된 run 은 안 건드린다 — 보류는 고장이 아니다
    ④ 닿지만 그 모듈을 열지 않는 컴포넌트도 같은 시간 한도로 접는다 (주소 설정 오류)
"""

from __future__ import annotations

from ardp_app_orchestrator import identity
from ardp_app_orchestrator.adapters.component import HealthReport
from ardp_app_orchestrator.adapters.transitions import Transitions
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages import external
from ardp_app_orchestrator.state import JobStatus, RunStatus, RunType

EXTRACTOR = ("ardp-extractor", "main")
TIMEOUT = 120


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        max_attempt_count=3,
        dispatch_timeout_minutes=TIMEOUT,
        _env_file=None,
    )


def _queued(repo: Transitions, title: str, *, waited_minutes: int) -> tuple[int, str]:
    """REQUESTED run 1건을 가진 RUNNING Job. 대기열에 들어온 지 `waited_minutes` 분."""
    job_id = repo.create_job(title=title, parameters={})
    assert repo.start_job(job_id)
    module = repo.module(*EXTRACTOR)
    assert module is not None
    input_uri = f"s3://ardp/job/{job_id}/src/a.pdf"
    run_id = identity.run_id(job_id, module.module_id, None, input_uri)
    assert repo.open_run(
        run_id=run_id,
        job_id=job_id,
        module_id=module.module_id,
        run_type=RunType.ONE_FILE,
        input_uri=input_uri,
        status=RunStatus.REQUESTED,
    )
    ago = {"job_id": job_id, "mins": waited_minutes}
    repo._conn.execute(
        "UPDATE ardp.orc_job SET status_changed_at = now() - make_interval(mins => %(mins)s)"
        " WHERE job_id = %(job_id)s",
        ago,
    )
    repo._conn.execute(
        "UPDATE ardp.orc_run SET created_at = now() - make_interval(mins => %(mins)s)"
        " WHERE job_id = %(job_id)s",
        ago,
    )
    return job_id, run_id


def _abandon(repo: Transitions, postgres_dsn: str) -> int:
    module = repo.module(*EXTRACTOR)
    assert module is not None
    return external.abandon_unsent(
        repo, _settings(postgres_dsn), module, cause="Connection refused"
    )


def test_a_run_never_sent_past_the_timeout_fails_and_closes_the_job(db, postgres_dsn) -> None:
    repo = Transitions(db)
    job_id, run_id = _queued(repo, "안 닿음", waited_minutes=TIMEOUT + 1)
    db.commit()

    assert _abandon(repo, postgres_dsn) == 1

    run = repo.run(run_id)
    assert run.status is RunStatus.FAILED
    assert run.attempt_seq == 1, "다음 시도를 열면 같은 주소로 같은 시간을 또 기다린다"
    assert "전송 못 함" in (run.status_msg or "")
    assert repo.job(job_id).status is not JobStatus.RUNNING, (
        "run 을 접고도 Job 이 RUNNING 이면 화면은 계속 폴링한다"
    )


def test_a_run_that_just_entered_the_queue_is_left_alone(db, postgres_dsn) -> None:
    repo = Transitions(db)
    job_id, run_id = _queued(repo, "막 들어옴", waited_minutes=TIMEOUT - 1)
    db.commit()

    assert _abandon(repo, postgres_dsn) == 0
    assert repo.run(run_id).status is RunStatus.REQUESTED
    assert repo.job(job_id).status is JobStatus.RUNNING


class _ClientWithoutTheModule:
    """닿지만 그 모듈을 열지 않는 컴포넌트 — 주소가 대역(stub)을 가리킬 때의 모습."""

    def __init__(self, url: str) -> None:
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def health(self) -> HealthReport:
        return HealthReport(component="fake", runs=("semantic_analysis",))


def _submit_without_the_module(monkeypatch, postgres_dsn: str):
    settings = _settings(postgres_dsn).model_copy(update={"extractor_url": "http://stub:9101"})
    monkeypatch.setattr(external, "OrchestratorSettings", lambda: settings)
    monkeypatch.setattr(external, "ComponentClient", _ClientWithoutTheModule)
    return external.run_submit(*EXTRACTOR, run_ref="test")


def test_a_component_without_the_module_ends_the_run_after_the_timeout(
    db, postgres_dsn, monkeypatch
) -> None:
    """예외로 끝내면 run 에 남는 것이 없어 30초마다 영원히 반복된다 — 닿지 않을 때와 같이 접는다."""
    repo = Transitions(db)
    job_id, run_id = _queued(repo, "모듈 미개방", waited_minutes=TIMEOUT + 1)
    db.commit()

    result = _submit_without_the_module(monkeypatch, postgres_dsn)

    assert result.failed == 1
    db.rollback()  # 다른 연결이 쓴 것을 읽는다
    run = repo.run(run_id)
    assert run.status is RunStatus.FAILED
    assert run.attempt_seq == 1
    assert "모듈을 열지 않는다" in (run.status_msg or "")
    assert repo.job(job_id).status is not JobStatus.RUNNING


def test_a_component_without_the_module_leaves_a_fresh_run_queued(
    db, postgres_dsn, monkeypatch
) -> None:
    repo = Transitions(db)
    job_id, run_id = _queued(repo, "모듈 미개방 · 막 들어옴", waited_minutes=TIMEOUT - 1)
    db.commit()

    result = _submit_without_the_module(monkeypatch, postgres_dsn)

    assert (result.claimed, result.failed) == (0, 0)
    db.rollback()
    assert repo.run(run_id).status is RunStatus.REQUESTED
    assert repo.job(job_id).status is JobStatus.RUNNING


def test_a_held_run_is_left_alone(db, postgres_dsn) -> None:
    repo = Transitions(db)
    job_id, run_id = _queued(repo, "보류", waited_minutes=TIMEOUT + 1)
    assert repo.hold(job_id, None)
    db.commit()

    assert _abandon(repo, postgres_dsn) == 0
    assert repo.run(run_id).status is RunStatus.REQUESTED
