"""센서 · 스케줄은 같은 잡의 런이 이미 대기 중이면 하나 더 넣지 않는다.

동시 실행 자리가 다 차면 센서는 30초마다, 스윕 스케줄은 10분마다 런을 넣어
대기열이 수백 개로 불어났다 (개발서버 551건). 대기 중인 런 하나가 다음 일을 똑같이
집으므로 더 넣을 이유가 없다.

실행 중(`STARTED`)인 런은 세지 않는다. 프로세스가 죽은 런이 `STARTED` 로 남아도
그 잡이 영원히 건너뛰어지지 않아야 한다.
"""

from __future__ import annotations

import uuid

import dagster as dg
import pytest
from ardp_app_orchestrator import definitions
from ardp_app_orchestrator.stages import external
from dagster import DagsterInstance
from dagster._core.storage.dagster_run import DagsterRun

#: (센서 · 스케줄, 그것이 띄우는 잡)
SENSORS = [
    (definitions.activate_jobs_sensor, definitions.activate_jobs_job),
    (definitions.connector_main_sensor, definitions.dispatch_connector_main_job),
    (definitions.extractor_main_sensor, definitions.dispatch_extractor_main_job),
    (
        definitions.domain_context_semantic_analysis_sensor,
        definitions.dispatch_domain_context_semantic_analysis_job,
    ),
    (
        definitions.domain_context_relation_analysis_sensor,
        definitions.dispatch_domain_context_relation_analysis_job,
    ),
    (definitions.packager_bundling_sensor, definitions.dispatch_packager_bundling_job),
    (definitions.packager_publishing_sensor, definitions.dispatch_packager_publishing_job),
]


@pytest.fixture(autouse=True)
def _always_work(monkeypatch: pytest.MonkeyPatch) -> None:
    """일감은 늘 있다 — 건너뛰는 이유가 대기열뿐이게."""
    monkeypatch.setattr(external, "has_work", lambda *_: True)
    monkeypatch.setattr(external, "has_jobs_to_start", lambda: True)


#: 대기 중인 런. QUEUED 는 테스트 인스턴스에서 원격 출처를 요구해 만들 수 없어서, 같은
#: 필터에 드는 NOT_STARTED 로 대신한다. QUEUED 가 필터에 있는지는 따로 본다.
WAITING = dg.DagsterRunStatus.NOT_STARTED


def _instance_with(job: dg.JobDefinition, status: dg.DagsterRunStatus) -> DagsterInstance:
    instance = DagsterInstance.ephemeral()
    instance.add_run(DagsterRun(job_name=job.name, run_id=str(uuid.uuid4()), status=status))
    return instance


def _evaluate(sensor, instance: DagsterInstance):
    return sensor(dg.build_sensor_context(instance=instance))


def test_the_waiting_filter_is_queued_and_not_started_only() -> None:
    assert set(definitions._NOT_YET_STARTED) == {
        dg.DagsterRunStatus.QUEUED,
        dg.DagsterRunStatus.NOT_STARTED,
    }


@pytest.mark.parametrize(("sensor", "job"), SENSORS, ids=lambda x: getattr(x, "name", ""))
def test_a_waiting_run_of_the_same_job_skips_the_tick(sensor, job) -> None:
    result = _evaluate(sensor, _instance_with(job, WAITING))

    assert isinstance(result, dg.SkipReason)
    assert "대기열" in (result.skip_message or "")


@pytest.mark.parametrize(("sensor", "job"), SENSORS, ids=lambda x: getattr(x, "name", ""))
def test_a_stuck_started_run_does_not_block_the_tick(sensor, job) -> None:
    """죽은 런이 STARTED 로 남아도 그 잡은 계속 런을 받는다."""
    result = _evaluate(sensor, _instance_with(job, dg.DagsterRunStatus.STARTED))

    assert isinstance(result, dg.RunRequest)


def test_a_waiting_run_of_another_job_does_not_skip() -> None:
    instance = _instance_with(definitions.dispatch_extractor_main_job, WAITING)

    assert isinstance(_evaluate(definitions.connector_main_sensor, instance), dg.RunRequest)


def test_the_sweep_schedule_does_not_pile_up() -> None:
    """스케줄 컨텍스트는 메모리 전용 인스턴스를 못 받아 임시 인스턴스를 쓴다."""
    with dg.instance_for_test() as instance:
        requested = definitions.sweep_schedule(dg.build_schedule_context(instance=instance))
        job = definitions.sweep_runs_job
        instance.add_run(DagsterRun(job_name=job.name, run_id=str(uuid.uuid4()), status=WAITING))
        skipped = definitions.sweep_schedule(dg.build_schedule_context(instance=instance))

    assert isinstance(requested, dg.RunRequest)
    assert isinstance(skipped, dg.SkipReason)
