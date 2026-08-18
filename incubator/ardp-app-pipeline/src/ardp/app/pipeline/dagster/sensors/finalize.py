"""finalize_sensor — 나머지 여섯과 대기열 판정 기준이 다르다.

「이 상태의 파일이 있나」가 아니라 「모든 파일이 끝난 Job이 있나」다. 그래서
`repo.pending(status)` 대신 `repo.pending_finalize_count()` 를 쓴다.
"""

from __future__ import annotations

from dagster import DefaultSensorStatus, RunRequest, SensorEvaluationContext, SkipReason, sensor

from ..jobs import finalize_job
from ..session import _session
from ._common import _already_running


@sensor(
    name="finalize_sensor",
    job=finalize_job,
    minimum_interval_seconds=30,
    default_status=DefaultSensorStatus.RUNNING,
)
def finalize_sensor(context: SensorEvaluationContext):
    if _already_running(context, finalize_job.name):
        return SkipReason("진행 중")
    with _session("sensor") as ctx:
        waiting = ctx.repo.pending_finalize_count()
    if not waiting:
        return SkipReason("일감 없음")
    return RunRequest(run_key=None, tags={"ardp/pending": str(waiting)})


__all__ = ["finalize_sensor"]
