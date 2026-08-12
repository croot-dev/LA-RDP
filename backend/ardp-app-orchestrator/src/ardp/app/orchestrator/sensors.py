"""센서 — 스케줄로 표현할 수 없는 «사건»에 반응한다.

스케줄이 «언제»라면 센서는 «무슨 일이 생기면»이다.

세 종류를 둔다.

    1. 원천 발견 센서    새 커넥터가 생기면 파티션을 등록한다
    2. 도착 센서         새 문서가 들어오면 그 파티션만 돌린다
    3. 실패 알림 센서    런이 깨지면 사람에게 알린다

센서도 자산과 같은 규칙을 따른다 — **엔진에 «묻기»만 하고 스스로 처리하지 않는다.**
"""

from __future__ import annotations

import dagster as dg
from ardp.app.orchestrator import partitions
from ardp.app.orchestrator.jobs import ai_ready_pipeline
from ardp.app.orchestrator.resources import ArdpResource


@dg.sensor(
    name="source_discovery",
    minimum_interval_seconds=300,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="새 원천을 발견하면 파티션으로 등록한다 — 원천 목록은 코드에 없다",
)
def source_discovery(context: dg.SensorEvaluationContext, ardp: ArdpResource):
    known = set(context.instance.get_dynamic_partitions(partitions.sources.name))
    found = set(ardp.runner.list_sources())

    added = sorted(found - known)
    if not added:
        return dg.SkipReason("새 원천 없음")

    return dg.SensorResult(
        dynamic_partitions_requests=[partitions.sources.build_add_request(added)],
    )


@dg.sensor(
    name="document_arrival",
    job=ai_ready_pipeline,
    minimum_interval_seconds=60,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="새 문서가 도착한 파티션만 돌린다 — 전량 재처리를 막는 장치",
)
def document_arrival(context: dg.SensorEvaluationContext, ardp: ArdpResource):
    cursor = context.cursor or ""
    pending = ardp.runner.pending_partitions(since=cursor)
    if not pending:
        return dg.SkipReason("도착한 문서 없음")

    return dg.SensorResult(
        run_requests=[
            dg.RunRequest(partition_key=key, run_key=f"{key}:{watermark}")
            for key, watermark in pending
        ],
        cursor=max(w for _k, w in pending),
    )


@dg.run_failure_sensor(
    name="run_failure_alert",
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="런 실패를 사람에게 알린다 — 조용히 실패하지 않게",
)
def run_failure_alert(context: dg.RunFailureSensorContext) -> None:
    """알림 «전송»은 하지 않는다. 로그로 남기고 OTel 이 가져간다.

    슬랙·이메일 어댑터를 여기 넣으면 오케스트레이터가 통신 채널을 알게 된다.
    그것은 엔진(또는 별도 알림 파이프라인)의 일이다.
    """
    context.log.error(
        f"run_failed job={context.dagster_run.job_name} "
        f"run_id={context.dagster_run.run_id} "
        f"error={context.failure_event.message}"
    )
