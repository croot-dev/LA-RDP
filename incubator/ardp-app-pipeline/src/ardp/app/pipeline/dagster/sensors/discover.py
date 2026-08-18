"""discover_sensor — 등록 대기열을 본다.

Job 생성 직후의 «즉시 트리거」가 놓쳐도 여기서 잡힌다.
"""

from __future__ import annotations

from dagster import DefaultSensorStatus, RunRequest, SensorEvaluationContext, SkipReason, sensor

from ..jobs import discover_job
from ..session import _session
from ._common import _already_running


@sensor(
    name="discover_sensor",
    job=discover_job,
    minimum_interval_seconds=30,
    default_status=DefaultSensorStatus.RUNNING,
)
def discover_sensor(context: SensorEvaluationContext):
    if _already_running(context, discover_job.name):
        return SkipReason("진행 중")
    with _session("sensor") as ctx:
        waiting = ctx.repo.pending_job_files()
    if not waiting:
        return SkipReason("일감 없음")
    return RunRequest(run_key=None, tags={"ardp/pending": str(waiting)})


__all__ = ["discover_sensor"]
