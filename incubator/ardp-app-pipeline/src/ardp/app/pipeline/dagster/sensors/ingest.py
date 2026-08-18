"""ingest_sensor — **커넥션마다 런을 하나씩** 띄운다.

소스가 여러 개면 런이 병렬로 뜨고, 서로 세션을 나눠 쓰지 않으므로 각자
자기 상한을 지킨다. 같은 커넥션에 둘이 뜨는 것은 태그가 막는다.
"""

from __future__ import annotations

from dagster import (
    DefaultSensorStatus,
    RunRequest,
    RunsFilter,
    SensorEvaluationContext,
    SkipReason,
    sensor,
)

from ...state import Status
from ..jobs import ingest_job
from ..session import _session
from ._common import _ACTIVE


@sensor(
    name="ingest_sensor",
    job=ingest_job,
    minimum_interval_seconds=30,
    default_status=DefaultSensorStatus.RUNNING,
)
def ingest_sensor(context: SensorEvaluationContext):
    with _session("sensor") as ctx:
        connections = ctx.repo.connections_pending(Status.DISCOVERED)
    if not connections:
        return SkipReason("일감 없음")

    busy = {
        run.tags.get("ardp/ingest-conn")
        for run in context.instance.get_runs(
            filters=RunsFilter(job_name=ingest_job.name, statuses=_ACTIVE), limit=50
        )
    }
    requests = [
        RunRequest(
            run_key=None,
            run_config={"ops": {"ingest_op": {"config": {"connection_id": cid}}}},
            tags={"ardp/ingest-conn": str(cid)},
        )
        for cid in connections
        if str(cid) not in busy
    ]
    return requests or SkipReason("모든 커넥션이 처리 중")


__all__ = ["ingest_sensor"]
