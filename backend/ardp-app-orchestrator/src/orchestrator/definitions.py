"""코드 로케이션 진입점. `workspace.yaml` 이 이 모듈을 가리킴.

**`dagster` 를 import 하는 곳은 여기뿐** — 그게 규칙 3 의 실체. 단계 본문은
`stages/external.py` 의 평범한 함수에 있고, 이 파일은 「언제 부를지」만 정함.

    activate_jobs   센서 30초   RUNNING 인데 run 0건인 Job → 1단계 run 생성
    dispatch_*      센서 30초   REQUESTED 인 그 단계 run 을 컨테이너로 (단계마다 하나)
    sweep_runs      스케줄 10분 만료된 run 회수

폴링 센서는 없음. 끝은 콜백이 알리고, 다음 단계 run 을 만드는 것도 그 콜백.
`make ui` → 잡 7개 · 센서 6개 · 스케줄 1개 (전부 기본 STOPPED).
"""

from __future__ import annotations

import dagster as dg

from orchestrator.stages import external

#: executor — op 를 «어디서» 돌릴지.
#: run_launcher = 「런 1개에 파드 1개」, executor = 「op 1개에 파드 1개」.
#: 로컬은 멀티프로세스로 충분. 어느 쪽인지는 config 가 정함 — 여기서 분기 안 함.
_executor = dg.multi_or_in_process_executor

#: **op 를 루프로 생성하지 않는다.** `dg.op(...)(fn)` 로 만들면 데코레이터가
#: 사라져 `test_09` 의 검사 4개(얇음 · 제어흐름 · pool · 봉투)가 **영원히 skip**.
#: 이 리포에서 4번 반복된 사고. 그래서 단계 5개를 손으로 5번 적는다.
#:
#: **`context` 에 타입을 안 붙인다** — 이 파일은 `from __future__ import annotations`
#: 를 쓰므로 주석이 문자열이 되고, dagster 가 그것을 못 풀어 «정의 로드 자체»가 깨짐.


# ── ① Job 활성화 ────────────────────────────────────────────────────


@dg.op(
    name="activate_jobs_op",
    pool="orchestrator",
    description="시작 안 된 Job 의 1단계 run 을 만든다",
)
def activate_jobs(context) -> None:
    made = external.start_jobs()
    context.log.info(f"activate_jobs: run {made}건 생성")
    context.add_output_metadata({"opened": made})


# ── ② 단계별 제출 — 표(PIPELINE)의 다섯 줄과 1:1 ────────────────────
#
# `pool` 이 컴포넌트별로 갈리는 것이 이 다섯을 나눈 이유. 하나로 묶으면 가장 느린
# 컴포넌트가 나머지를 굶긴다. `ardp-connector` 가 둘인 것은 `run` 이 다르기 때문.


@dg.op(
    name="dispatch_connector_main_op",
    pool="connector",
    description="REQUESTED 인 connector/main run 을 보낸다",
)
def dispatch_connector_main(context) -> None:
    result = external.run_submit("ardp-connector", "main", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_extractor_main_op",
    pool="extractor",
    description="REQUESTED 인 extractor/main run 을 보낸다",
)
def dispatch_extractor_main(context) -> None:
    result = external.run_submit("ardp-extractor", "main", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_domain_agent_main_op",
    pool="domain_agent",
    description="REQUESTED 인 domain-agent/main run 을 보낸다",
)
def dispatch_domain_agent_main(context) -> None:
    result = external.run_submit("ardp-domain-agent", "main", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_packager_main_op",
    pool="packager",
    description="REQUESTED 인 packager/main run 을 보낸다",
)
def dispatch_packager_main(context) -> None:
    result = external.run_submit("ardp-packager", "main", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_connector_deliver_op",
    pool="connector",
    description="REQUESTED 인 connector/deliver run 을 보낸다",
)
def dispatch_connector_deliver(context) -> None:
    result = external.run_submit("ardp-connector", "deliver", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


# ── ③ 만료 회수 ─────────────────────────────────────────────────────


@dg.op(
    name="sweep_runs_op", pool="orchestrator", description="만료된 run 을 되돌린다 — 콜백 유실 복구"
)
def sweep_runs(context) -> None:
    swept = external.run_sweep()
    context.log.info(f"sweep_runs: 되돌림 {swept}건")
    context.add_output_metadata({"swept": swept})


# ── 잡 — op 1개를 감싸는 껍데기. 본문이 1줄인 것이 정상 ──────────────
# op 이름에 `_op` 가 붙는 이유: Dagster 는 op 이름과 job 의 그래프 이름이 저장소 안에서
# 겹치는 것을 거부한다. 같은 이름이면 정의 로드가 통째로 실패해 센서가 하나도 안 보인다.
# 2줄이 되는 날은 순서가 생긴 것이므로 `stages/table.py` 의 `PIPELINE` 을 먼저 볼 것.


@dg.job(
    name="activate_jobs", description="Job 을 시작한다 — 1단계 run 생성", executor_def=_executor
)
def activate_jobs_job() -> None:
    activate_jobs()


@dg.job(name="dispatch_connector_main", description="수집 요청을 보낸다", executor_def=_executor)
def dispatch_connector_main_job() -> None:
    dispatch_connector_main()


@dg.job(name="dispatch_extractor_main", description="추출 요청을 보낸다", executor_def=_executor)
def dispatch_extractor_main_job() -> None:
    dispatch_extractor_main()


@dg.job(name="dispatch_domain_agent_main", description="분석 요청을 보낸다", executor_def=_executor)
def dispatch_domain_agent_main_job() -> None:
    dispatch_domain_agent_main()


@dg.job(name="dispatch_packager_main", description="봉인 요청을 보낸다", executor_def=_executor)
def dispatch_packager_main_job() -> None:
    dispatch_packager_main()


@dg.job(name="dispatch_connector_deliver", description="전송 요청을 보낸다", executor_def=_executor)
def dispatch_connector_deliver_job() -> None:
    dispatch_connector_deliver()


@dg.job(name="sweep_runs", description="콜백이 안 온 run 을 되돌린다", executor_def=_executor)
def sweep_runs_job() -> None:
    sweep_runs()


# ── 센서 — **기본값 `STOPPED`** ─────────────────────────────────────
# `dagster dev` 를 띄우는 것만으로 실제 DB 에 자동 처리가 시작되면 안 됨.
# 켜는 것은 `dagsterctl sensor on`.
#
# **빈 대기열에 런을 띄우지 않는다.** 30초마다 빈 런이 쌓이면 런 이력이 잡음으로
# 차고 「무엇이 실제로 돌았나」를 못 읽게 됨.

_INTERVAL = 30


@dg.sensor(
    job=activate_jobs_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="시작 대기 Job 이 있을 때만 런을 띄운다",
)
def activate_jobs_sensor() -> dg.RunRequest | dg.SkipReason:
    if not external.has_jobs_to_start():
        return dg.SkipReason("시작할 Job 이 없다")
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_connector_main_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="connector/main 대기열이 비지 않았을 때만",
)
def connector_main_sensor() -> dg.RunRequest | dg.SkipReason:
    if not external.has_work("ardp-connector", "main"):
        return dg.SkipReason("REQUESTED 인 connector/main run 이 없다")
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_extractor_main_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="extractor/main 대기열이 비지 않았을 때만",
)
def extractor_main_sensor() -> dg.RunRequest | dg.SkipReason:
    if not external.has_work("ardp-extractor", "main"):
        return dg.SkipReason("REQUESTED 인 extractor/main run 이 없다")
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_domain_agent_main_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="domain-agent/main 대기열이 비지 않았을 때만",
)
def domain_agent_main_sensor() -> dg.RunRequest | dg.SkipReason:
    if not external.has_work("ardp-domain-agent", "main"):
        return dg.SkipReason("REQUESTED 인 domain-agent/main run 이 없다")
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_packager_main_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="packager/main 대기열이 비지 않았을 때만",
)
def packager_main_sensor() -> dg.RunRequest | dg.SkipReason:
    if not external.has_work("ardp-packager", "main"):
        return dg.SkipReason("REQUESTED 인 packager/main run 이 없다")
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_connector_deliver_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="connector/deliver 대기열이 비지 않았을 때만",
)
def connector_deliver_sensor() -> dg.RunRequest | dg.SkipReason:
    if not external.has_work("ardp-connector", "deliver"):
        return dg.SkipReason("REQUESTED 인 connector/deliver run 이 없다")
    return dg.RunRequest()


#: **센서가 아니라 스케줄인 이유** — 스윕은 「일감이 있을 때」가 아니라
#: 「시간이 지났을 때」 도는 일. 대기열을 봐도 만료 여부는 안 보임.
@dg.schedule(
    job=sweep_runs_job,
    cron_schedule="*/10 * * * *",
    default_status=dg.DefaultScheduleStatus.STOPPED,
    description="10분마다 만료된 run 을 회수한다",
)
def sweep_schedule() -> dg.RunRequest:
    return dg.RunRequest()


defs = dg.Definitions(
    jobs=[
        activate_jobs_job,
        dispatch_connector_main_job,
        dispatch_extractor_main_job,
        dispatch_domain_agent_main_job,
        dispatch_packager_main_job,
        dispatch_connector_deliver_job,
        sweep_runs_job,
    ],
    sensors=[
        activate_jobs_sensor,
        connector_main_sensor,
        extractor_main_sensor,
        domain_agent_main_sensor,
        packager_main_sensor,
        connector_deliver_sensor,
    ],
    schedules=[sweep_schedule],
    executor=_executor,
)
