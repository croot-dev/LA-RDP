"""센서 공용 부품 — 「일감이 있을 때만 job을 띄운다」.

크론은 틱마다 «무조건» 제출한다. 일감이 없어도 뜨고, 앞 런이 아직 돌아도
제출되어 QUEUED 가 쌓인다. 센서로 바꾸면 셋이 한 번에 해결된다 — 빈 런 소멸 ·
QUEUED 누적 소멸 · 공급 병목 해소.
"""

from __future__ import annotations

from dagster import (
    DagsterRunStatus,
    DefaultSensorStatus,
    RunRequest,
    RunsFilter,
    SensorEvaluationContext,
    SkipReason,
    sensor,
)

from ...state import Status
from ..session import _session

_ACTIVE = [DagsterRunStatus.QUEUED, DagsterRunStatus.STARTING, DagsterRunStatus.STARTED]


def _already_running(context: SensorEvaluationContext, job_name: str) -> bool:
    return bool(
        context.instance.get_runs(filters=RunsFilter(job_name=job_name, statuses=_ACTIVE), limit=1)
    )


def _queue_sensor(job_def, status: Status, label: str):
    """「이 상태의 파일이 있으면 런을 하나」 — extract·analyze 네 개가 같은 모양이다."""

    @sensor(
        name=f"{label}_sensor",
        job=job_def,
        minimum_interval_seconds=30,
        default_status=DefaultSensorStatus.RUNNING,
    )
    def _sensor(context: SensorEvaluationContext):
        if _already_running(context, job_def.name):
            return SkipReason("진행 중")
        with _session("sensor") as ctx:
            waiting = ctx.repo.pending(status)
        if not waiting:
            return SkipReason("일감 없음")
        return RunRequest(run_key=None, tags={"ardp/pending": str(waiting)})

    return _sensor


__all__ = ["_ACTIVE", "_already_running", "_queue_sensor"]
