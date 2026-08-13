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

#: 봉투를 얼마나 들고 있을 것인가. 실패한 런을 사람이 들여다볼 시간은 남기되,
#: 무한정 쌓이지는 않게. 하루면 「어제 밤에 깨진 것」까지 닿는다.
HANDOFF_RETENTION_HOURS = 24


@dg.sensor(
    name="source_discovery",
    minimum_interval_seconds=300,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="새 원천을 발견하면 파티션으로 등록한다 — 원천 목록은 코드에 없다",
)
def source_discovery(context: dg.SensorEvaluationContext, ardp: ArdpResource):
    """**원천 목록은 코드에 없다.** 고객이 등록하고 «확정한» 것이 원천이다.

    예전에는 `JobRunnerPort.list_sources()` 가 답했다. ADR 0004 로 그 포트가
    사라졌고, 지금은 DataConnector 의 **확정된 spec** 이 그 사실을 소유한다
    (connection → 스캔 → 선택 → apply).

    ── 컴포넌트가 안 뜨면 «없다»고 하지 않는다 ──────────────────────
    빈 목록을 돌려주면 파티션이 하나도 안 생기고, 그것은 「원천이 없다」와
    구분되지 않는다. 그래서 못 물었을 때는 그렇게 말하고 넘어간다.
    """
    try:
        found = set(ardp.list_sources())
    except Exception as exc:  # noqa: BLE001 — 어떤 실패든 «못 물었다»로 보고한다
        return dg.SkipReason(f"DataConnector 에 묻지 못했다 ({type(exc).__name__}) — {exc}")

    known = set(context.instance.get_dynamic_partitions(partitions.sources.name))
    added = sorted(found - known)
    if not added:
        return dg.SkipReason(f"새 원천 없음 (확정된 정의 {len(found)}건)")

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
    """**«무엇이 새로 들어왔나»의 워터마크가 아직 없다.**

    예전에는 러너가 `pending_partitions(since=cursor)` 로 답했다. 새 모델에서
    그 사실을 아는 것은 DataConnector 다 — 스캔이 언제 돌았고 어떤 spec 이
    갱신됐는지가 `scan` 테이블에 있다.

    추측으로 런을 띄우지 않는다. 잘못 띄운 런은 전량 재처리가 되고, 그 비용은
    「센서가 잘 돌고 있다」로 보이는 채로 나간다.
    """
    del context, ardp
    return dg.SkipReason(
        "도착 워터마크의 출처가 아직 연결되지 않았다 — DataConnector 의 scan 이력을 묻도록 잇는다"
    )


@dg.sensor(
    name="handoff_cleanup",
    minimum_interval_seconds=3600,
    #: **다른 센서와 달리 켜진 채로 둔다.** 이것은 «업무»가 아니라 «청소»다.
    #: 꺼진 채로 배포되면 handoff 테이블이 런 수만큼 자라고, 그 사실은
    #: 디스크가 찰 때까지 아무 증상도 내지 않는다.
    default_status=dg.DefaultSensorStatus.RUNNING,
    description="다 쓴 봉투를 지운다 — 런이 끝나면 아무도 보지 않는다",
)
def handoff_cleanup(context: dg.SensorEvaluationContext):
    """나이로 지운다. 종료 이벤트에 기대지 않는 이유는 `HandoffStore.prune` 에 적혀 있다."""
    from ardp.app.orchestrator.handoff import HandoffStore

    removed = HandoffStore.shared().prune(HANDOFF_RETENTION_HOURS)
    context.log.info(f"handoff pruned: {removed} rows")
    return dg.SkipReason(f"봉투 {removed}건 정리 (보관 {HANDOFF_RETENTION_HOURS}시간)")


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
