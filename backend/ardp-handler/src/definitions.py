"""코드 로케이션 진입점. `workspace.yaml` 이 이 모듈을 가리킴.

**`dagster` 를 import 하는 곳은 여기뿐** — 그게 규칙 3 의 실체. 단계 본문은
`stages/external.py` 의 평범한 함수에 있고, 이 파일은 「언제 부를지」만 정함.

    activate_jobs   센서 30초   RUNNING 인데 run 0건인 Job → 1단계 run 생성
    dispatch_*      센서 30초   REQUESTED 인 그 단계 run 을 컨테이너로 (단계마다 하나)
    sweep_runs      스케줄 10분 만료된 run 회수
    asset_events    센서 30초   끝난 단계 → 에셋 실체화 이벤트 · 시작된 Job → 파티션 등록
    ardp/* × 6      에셋       Job 파티션 × 단계. 백필이 부르면 끊긴 자리를 «열어 두고» 끝난다

폴링 센서는 없음. 끝은 콜백이 알리고, 다음 단계 run 을 만드는 것도 그 콜백.
**에셋은 실행하지 않는다 — 기록하고 재개한다** (`stages/assets.py`). 정상 종료는
`asset_events_sensor` 가 런 없이 실체화 이벤트로 적고, 백필 런은 실패한 run 에 새 시도를
열어 두고 즉시 끝난다. 실제 전송은 그대로 `dispatch_*` 다. 그래서 에셋 런이 컴포넌트를
기다리며 실행 슬롯을 쥐는 일이 없다 (CLAUDE.md 3장).
`make ui` → 잡 11개 · 센서 10개 · 스케줄 1개 · 에셋 6개 (전부 기본 STOPPED).
"""

from __future__ import annotations

import dagster as dg

from .stages import assets, external

#: executor — op 를 «어디서» 돌릴지.
#: run_launcher = 「런 1개에 파드 1개」, executor = 「op 1개에 파드 1개」.
#: 로컬은 멀티프로세스로 충분. 어느 쪽인지는 config 가 정함 — 여기서 분기 안 함.
_executor = dg.multi_or_in_process_executor

#: **op 를 루프로 생성하지 않는다.** `dg.op(...)(fn)` 로 만들면 데코레이터가
#: 사라져 `test_09` 의 검사 4개(얇음 · 제어흐름 · pool · 봉투)가 **영원히 skip**.
#: 이 리포에서 4번 반복된 사고. 그래서 단계 6개를 손으로 6번 적는다.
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


# ── ② 단계별 제출 — 표(PIPELINE)의 여섯 줄 + 사슬 밖 둘(판 스냅샷 · 제안 가져오기) ──────
#
# `pool` 이 컴포넌트별로 갈리는 것이 이 여덟을 나눈 이유. 하나로 묶으면 가장 느린
# 컴포넌트가 나머지를 굶긴다. 패키저가 둘인 것은 모듈이 다르기 때문.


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
    name="dispatch_domain_context_semantic_analysis_op",
    pool="domain_context",
    description="REQUESTED 인 domain-context/semantic_analysis run 을 보낸다",
)
def dispatch_domain_context_semantic_analysis(context) -> None:
    result = external.run_submit(
        "ardp-domain-context-semantic", "semantic_analysis", run_ref=context.run_id
    )
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_domain_context_relation_analysis_op",
    pool="domain_context",
    description="REQUESTED 인 domain-context/relation_analysis run 을 보낸다",
)
def dispatch_domain_context_relation_analysis(context) -> None:
    result = external.run_submit(
        "ardp-domain-context-relation", "relation_analysis", run_ref=context.run_id
    )
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_governance_policy_snapshot_op",
    pool="governance",
    description="REQUESTED 인 governance/policy_snapshot run 을 보낸다 — Job 의 판(gov.json)",
)
def dispatch_governance_policy_snapshot(context) -> None:
    result = external.run_submit("ardp-governance", "policy_snapshot", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_governance_proposal_import_op",
    pool="governance",
    description="REQUESTED 인 governance/proposal_import run 을 보낸다 — 의미 분석의 제안을 후보로",
)
def dispatch_governance_proposal_import(context) -> None:
    result = external.run_submit("ardp-governance", "proposal_import", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_packager_bundling_op",
    pool="packager",
    description="REQUESTED 인 packager/bundling run 을 보낸다",
)
def dispatch_packager_bundling(context) -> None:
    result = external.run_submit("ardp-packager", "bundling", run_ref=context.run_id)
    context.log.info(str(result))
    context.add_output_metadata({"claimed": result.claimed, "ok": result.succeeded})


@dg.op(
    name="dispatch_packager_publishing_op",
    pool="packager",
    description="REQUESTED 인 packager/publishing run 을 보낸다",
)
def dispatch_packager_publishing(context) -> None:
    result = external.run_submit("ardp-packager", "publishing", run_ref=context.run_id)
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


@dg.job(
    name="dispatch_domain_context_semantic_analysis",
    description="의미 분석 요청을 보낸다",
    executor_def=_executor,
)
def dispatch_domain_context_semantic_analysis_job() -> None:
    dispatch_domain_context_semantic_analysis()


@dg.job(
    name="dispatch_domain_context_relation_analysis",
    description="관계 분석 요청을 보낸다",
    executor_def=_executor,
)
def dispatch_domain_context_relation_analysis_job() -> None:
    dispatch_domain_context_relation_analysis()


@dg.job(
    name="dispatch_governance_policy_snapshot",
    description="판 스냅샷 요청을 보낸다 — 의미 분석이 이것을 기다린다",
    executor_def=_executor,
)
def dispatch_governance_policy_snapshot_job() -> None:
    dispatch_governance_policy_snapshot()


@dg.job(
    name="dispatch_governance_proposal_import",
    description="제안 가져오기 요청을 보낸다 — 관계 분석이 이것을 기다린다",
    executor_def=_executor,
)
def dispatch_governance_proposal_import_job() -> None:
    dispatch_governance_proposal_import()


@dg.job(name="dispatch_packager_bundling", description="봉인 요청을 보낸다", executor_def=_executor)
def dispatch_packager_bundling_job() -> None:
    dispatch_packager_bundling()


@dg.job(
    name="dispatch_packager_publishing", description="발행 요청을 보낸다", executor_def=_executor
)
def dispatch_packager_publishing_job() -> None:
    dispatch_packager_publishing()


@dg.job(name="sweep_runs", description="콜백이 안 온 run 을 되돌린다", executor_def=_executor)
def sweep_runs_job() -> None:
    sweep_runs()


# ── 센서 — **기본값 `STOPPED`** ─────────────────────────────────────
# `dagster dev` 를 띄우는 것만으로 실제 DB 에 자동 처리가 시작되면 안 됨.
# 켜는 것은 `dagsterctl sensor on`.
#
# **빈 대기열에 런을 띄우지 않는다.** 틱마다 빈 런이 쌓이면 런 이력이 잡음으로
# 차고 「무엇이 실제로 돌았나」를 못 읽게 됨.

_INTERVAL = 10
#: Job 시작 · 수집 발송 센서의 주기. 시작 버튼에서 수집 요청까지 거치는 두 센서만 단축.
#: 데몬 한 바퀴가 5초라(dagster `MIN_INTERVAL_LOOP_TIME`) 실제 간격은 5초가 하한.
#: 5 로 두면 경과 시간이 4.99초로 찍힌 바퀴를 건너뛰어 10초가 되므로 5 미만 필요
#: (2026-11-09 개발서버 실측, 5초 설정에서 틱 19회 중 14회가 10초 간격).
_START_INTERVAL = 3

#: 「아직 출발하지 않은」 런. 이 잡의 런이 여기 있으면 하나 더 넣지 않는다.
#: 실행 중(`STARTED`)은 세지 않는다 — 프로세스가 죽은 런이 STARTED 로 남으면
#: 그 잡이 영원히 건너뛰어진다. 쌓임만 막고 멈춤은 만들지 않는다.
_NOT_YET_STARTED = [dg.DagsterRunStatus.QUEUED, dg.DagsterRunStatus.NOT_STARTED]
_ALREADY_WAITING = "이 잡의 런이 이미 대기열에 있다 — 쌓지 않는다"
#: `has_work` 가 거짓인 두 경우 — 대기열이 비었거나, 컴포넌트가 in-flight 상한까지 처리 중.
_NOTHING_TO_SEND = "보낼 수 있는 run 이 없다 — 대기열이 비었거나 in-flight 상한"


def _already_waiting(
    context: dg.SensorEvaluationContext | dg.ScheduleEvaluationContext, job
) -> bool:
    """이 잡의 런이 대기열에 이미 있는가.

    대기열이 막히면(동시 실행 자리가 다 찼을 때) 센서 · 스케줄은 주기마다 런을
    넣어 수백 개가 쌓인다. 대기 중인 런 하나가 다음 일을 똑같이 집으므로 더 넣을
    이유가 없다.
    """
    records = context.instance.get_run_records(
        filters=dg.RunsFilter(job_name=job.name, statuses=_NOT_YET_STARTED), limit=1
    )
    return bool(records)


@dg.sensor(
    job=activate_jobs_job,
    minimum_interval_seconds=_START_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="시작 대기 Job 이 있을 때만 런을 띄운다",
)
def activate_jobs_sensor(context: dg.SensorEvaluationContext) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, activate_jobs_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_jobs_to_start():
        return dg.SkipReason("시작할 Job 이 없다")
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_connector_main_job,
    minimum_interval_seconds=_START_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="connector/main 대기열이 비지 않았을 때만",
)
def connector_main_sensor(context: dg.SensorEvaluationContext) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_connector_main_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-connector", "main"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_extractor_main_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="extractor/main 대기열이 비지 않았을 때만",
)
def extractor_main_sensor(context: dg.SensorEvaluationContext) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_extractor_main_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-extractor", "main"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_domain_context_semantic_analysis_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="domain-context/semantic_analysis 대기열이 비지 않았을 때만",
)
def domain_context_semantic_analysis_sensor(
    context: dg.SensorEvaluationContext,
) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_domain_context_semantic_analysis_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-domain-context-semantic", "semantic_analysis"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_domain_context_relation_analysis_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="domain-context/relation_analysis 대기열이 비지 않았을 때만",
)
def domain_context_relation_analysis_sensor(
    context: dg.SensorEvaluationContext,
) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_domain_context_relation_analysis_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-domain-context-relation", "relation_analysis"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_governance_policy_snapshot_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="governance/policy_snapshot 대기열이 비지 않았을 때만",
)
def governance_policy_snapshot_sensor(
    context: dg.SensorEvaluationContext,
) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_governance_policy_snapshot_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-governance", "policy_snapshot"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_governance_proposal_import_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="governance/proposal_import 대기열이 비지 않았을 때만",
)
def governance_proposal_import_sensor(
    context: dg.SensorEvaluationContext,
) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_governance_proposal_import_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-governance", "proposal_import"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_packager_bundling_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="packager/bundling 대기열이 비지 않았을 때만",
)
def packager_bundling_sensor(context: dg.SensorEvaluationContext) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_packager_bundling_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-packager", "bundling"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


@dg.sensor(
    job=dispatch_packager_publishing_job,
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="packager/publishing 대기열이 비지 않았을 때만",
)
def packager_publishing_sensor(
    context: dg.SensorEvaluationContext,
) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, dispatch_packager_publishing_job):
        return dg.SkipReason(_ALREADY_WAITING)
    if not external.has_work("ardp-packager", "publishing"):
        return dg.SkipReason(_NOTHING_TO_SEND)
    return dg.RunRequest()


#: **센서가 아니라 스케줄인 이유** — 스윕은 「일감이 있을 때」가 아니라
#: 「시간이 지났을 때」 도는 일. 대기열을 봐도 만료 여부는 안 보임.
@dg.schedule(
    job=sweep_runs_job,
    cron_schedule="*/10 * * * *",
    default_status=dg.DefaultScheduleStatus.STOPPED,
    description="10분마다 만료된 run 을 회수한다",
)
def sweep_schedule(context: dg.ScheduleEvaluationContext) -> dg.RunRequest | dg.SkipReason:
    if _already_waiting(context, sweep_runs_job):
        return dg.SkipReason(_ALREADY_WAITING)
    return dg.RunRequest()


# ── 에셋 층 — 기록과 재개. 실행은 위의 센서·콜백이 한다 ────────────
#
# 에셋 하나 = 「Job 파티션 × 단계의 결과 집합」. 파일마다 에셋을 만들지 않는다
# (100만 파티션). `deps` 가 표(`PIPELINE`)의 순서를 그대로 그린다.
# 이름은 `{순번}_{컴포넌트}` 다 — 그래프의 노드 라벨이 마지막 세그먼트라 모듈 이름을
# 붙이면 읽히지 않고, 순번이 없으면 목록이 알파벳순으로 흩어진다. 도메인 에이전트와
# 패키저가 두 번씩 나오므로 순번이 곧 신원이다 (2026-09-07). 값의 출처는
# `stages/assets.asset_key` 하나이고, 여기 적은 이름은 그것과 같아야 한다 (단위 테스트가 지킨다).
#
# **본문이 두 줄이고 `if` 가 없는 이유** — `resume_stage` 가 «목록»을 돌려준다.
# 끝나 있으면 실체화 재료 1건, 아니면 빈 목록. 빈 목록을 `yield from` 하면 이 런은
# 아무것도 실체화하지 않고 «성공»으로 끝나며(`output_required=False`), 뒤 단계는
# 건너뛴다. 끝난 뒤의 실체화는 아래 `asset_events_sensor` 가 적는다.
#
# 백필의 선택 단위는 «Job × 단계»다. 그 단계에서 이미 성공한 파일은 다시 보내지 않고
# 격리된(FAILED) run 만 새 시도를 받는다. 성공 결과의 재계산은 새 Job 이다.

#: 파티션 = `job_id`. Job 이 `DRAFT` 를 떠나는 순간 센서가 등록한다.
JOB_PARTITIONS = dg.DynamicPartitionsDefinition(name="ardp_jobs")

_GROUP = "ardp_pipeline"

# ── 버전 — 엔진이 실체화 이벤트의 «시스템 태그»로 읽는다 ───────────────
#
# 값은 `assets.Versions` 가 만들고(엔진을 모른다), 태그 이름은 여기서만 안다.
#   code_version   = 콜백이 실어 온 컴포넌트 버전 — 에셋 데코레이터의 정적 `code_version` 이
#                    아니다. 일은 컨테이너가 했고, 그 버전은 콜백이 올 때까지 모른다.
#                    백필 런에서는 엔진이 정적 값을 먼저 적지만 사용자 태그가 덮는다.
#   data_version   = 성공한 시도 집합의 지문 (`assets.data_version`)
#   input_data_version/<앞 단계 키> = 앞 단계의 같은 지문. 이것과 앞 단계의 «지금» data_version
#                    이 다르면 엔진이 「입력이 바뀌었다」를 표시한다.
# 태그 이름은 Dagster 의 `dagster/…` 시스템 태그다 — `dagster._core.definitions.data_version`.
_CODE_VERSION_TAG = "dagster/code_version"
_DATA_VERSION_TAG = "dagster/data_version"
_DATA_VERSION_IS_USER_PROVIDED_TAG = "dagster/data_version_is_user_provided"
_INPUT_DATA_VERSION_TAG = "dagster/input_data_version"


def _version_tags(versions: assets.Versions) -> dict[str, str]:
    """`data_version` 은 여기 없다 — 백필 런은 `MaterializeResult(data_version=)` 가 적는다."""
    tags: dict[str, str] = {}
    if versions.code is not None:
        tags[_CODE_VERSION_TAG] = versions.code
    for component_nm, module_nm, data in versions.upstream:
        key = dg.AssetKey(assets.asset_key(component_nm, module_nm)).to_user_string()
        tags[f"{_INPUT_DATA_VERSION_TAG}/{key}"] = data
    return tags


def _materialized(record: assets.Record) -> dg.MaterializeResult:
    """백필 런 안의 실체화 — 런이 있으므로 엔진이 run_id 와 함께 적는다."""
    return dg.MaterializeResult(
        metadata=record.metadata,
        data_version=dg.DataVersion(record.versions.data),
        tags=_version_tags(record.versions),
    )


def _materialization(record: assets.Record) -> dg.AssetMaterialization:
    """센서가 런 «없이» 적는 실체화 — 태그를 전부 손으로 싣는다."""
    return dg.AssetMaterialization(
        asset_key=dg.AssetKey(assets.asset_key(record.done.component_nm, record.done.module_nm)),
        partition=str(record.done.job_id),
        metadata=record.metadata,
        tags={
            _DATA_VERSION_TAG: record.versions.data,
            _DATA_VERSION_IS_USER_PROVIDED_TAG: "true",
            **_version_tags(record.versions),
        },
    )


@dg.asset(
    name="1_ardp_connector",
    key_prefix=["ardp"],
    partitions_def=JOB_PARTITIONS,
    output_required=False,
    group_name=_GROUP,
    pool="orchestrator",
    description="1. ardp-connector/main — 수집. 백필은 실패한 run 만 다시 연다",
)
def connector_main(context):
    done = assets.resume_stage(
        "ardp-connector",
        "main",
        job_id=int(context.partition_key),
        backfill_engine_run_id=context.run_id,
    )
    yield from map(_materialized, done)


@dg.asset(
    name="2_ardp_extractor",
    key_prefix=["ardp"],
    deps=[connector_main],
    partitions_def=JOB_PARTITIONS,
    output_required=False,
    group_name=_GROUP,
    pool="orchestrator",
    description="2. ardp-extractor/main — 파싱·구조·청크. 백필은 실패한 run 만 다시 연다",
)
def extractor_main(context):
    done = assets.resume_stage(
        "ardp-extractor",
        "main",
        job_id=int(context.partition_key),
        backfill_engine_run_id=context.run_id,
    )
    yield from map(_materialized, done)


@dg.asset(
    name="3_ardp_domain_context_semantic",
    key_prefix=["ardp"],
    deps=[extractor_main],
    partitions_def=JOB_PARTITIONS,
    output_required=False,
    group_name=_GROUP,
    pool="orchestrator",
    description="3. ardp-domain-context/semantic_analysis — 파일별 의미 분석",
)
def domain_context_semantic_analysis(context):
    done = assets.resume_stage(
        "ardp-domain-context-semantic",
        "semantic_analysis",
        job_id=int(context.partition_key),
        backfill_engine_run_id=context.run_id,
    )
    yield from map(_materialized, done)


@dg.asset(
    name="4_ardp_domain_context_relation",
    key_prefix=["ardp"],
    deps=[domain_context_semantic_analysis],
    partitions_def=JOB_PARTITIONS,
    output_required=False,
    group_name=_GROUP,
    pool="orchestrator",
    description="4. ardp-domain-context/relation_analysis — 관계 분석 (배리어)",
)
def domain_context_relation_analysis(context):
    done = assets.resume_stage(
        "ardp-domain-context-relation",
        "relation_analysis",
        job_id=int(context.partition_key),
        backfill_engine_run_id=context.run_id,
    )
    yield from map(_materialized, done)


@dg.asset(
    name="5_ardp_packager",
    key_prefix=["ardp"],
    deps=[domain_context_relation_analysis],
    partitions_def=JOB_PARTITIONS,
    output_required=False,
    group_name=_GROUP,
    pool="orchestrator",
    description="5. ardp-packager/bundling — 팩 봉인 (배리어)",
)
def packager_bundling(context):
    done = assets.resume_stage(
        "ardp-packager",
        "bundling",
        job_id=int(context.partition_key),
        backfill_engine_run_id=context.run_id,
    )
    yield from map(_materialized, done)


@dg.asset(
    name="6_ardp_packager",
    key_prefix=["ardp"],
    deps=[packager_bundling],
    partitions_def=JOB_PARTITIONS,
    output_required=False,
    group_name=_GROUP,
    pool="orchestrator",
    description="6. ardp-packager/publishing — 목적지로 발행 (배리어 · 목적지)",
)
def packager_publishing(context):
    done = assets.resume_stage(
        "ardp-packager",
        "publishing",
        job_id=int(context.partition_key),
        backfill_engine_run_id=context.run_id,
    )
    yield from map(_materialized, done)


PIPELINE_ASSETS = [
    connector_main,
    extractor_main,
    domain_context_semantic_analysis,
    domain_context_relation_analysis,
    packager_bundling,
    packager_publishing,
]

#: 백필 UI 가 고를 «이름 있는» 잡. 없어도 엔진이 암묵 잡을 만들지만, 이름이 있어야
#: 「무엇을 돌렸나」가 런 이력에서 읽힌다.
ardp_assets_job = dg.define_asset_job(
    name="ardp_assets",
    selection=dg.AssetSelection.groups(_GROUP),
    executor_def=_executor,
    description="Job 파티션 × 단계 — 백필로 끊긴 자리를 다시 연다",
)


@dg.sensor(
    minimum_interval_seconds=_INTERVAL,
    default_status=dg.DefaultSensorStatus.STOPPED,
    description="끝난 단계를 에셋 실체화로 기록하고, 시작된 Job 을 파티션으로 등록한다",
)
def asset_events_sensor(context) -> dg.SensorResult | dg.SkipReason:
    seen = assets.poll(context.cursor)
    if not seen.jobs and not seen.stages:
        return dg.SkipReason("새로 끝난 단계가 없다")
    return dg.SensorResult(
        dynamic_partitions_requests=(
            [JOB_PARTITIONS.build_add_request([str(j) for j in seen.jobs])] if seen.jobs else []
        ),
        asset_events=[_materialization(s) for s in seen.stages],
        cursor=seen.cursor,
    )


defs = dg.Definitions(
    assets=PIPELINE_ASSETS,
    jobs=[
        activate_jobs_job,
        dispatch_connector_main_job,
        dispatch_extractor_main_job,
        dispatch_domain_context_semantic_analysis_job,
        dispatch_domain_context_relation_analysis_job,
        dispatch_governance_policy_snapshot_job,
        dispatch_governance_proposal_import_job,
        dispatch_packager_bundling_job,
        dispatch_packager_publishing_job,
        sweep_runs_job,
        ardp_assets_job,
    ],
    sensors=[
        activate_jobs_sensor,
        connector_main_sensor,
        extractor_main_sensor,
        domain_context_semantic_analysis_sensor,
        domain_context_relation_analysis_sensor,
        governance_policy_snapshot_sensor,
        governance_proposal_import_sensor,
        packager_bundling_sensor,
        packager_publishing_sensor,
        asset_events_sensor,
    ],
    schedules=[sweep_schedule],
    executor=_executor,
)
