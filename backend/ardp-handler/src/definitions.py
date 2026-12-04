"""Dagster 코드 로케이션 진입점. `workspace.yaml` 이 이 모듈을 가리킴.

`dagster` 를 import 하는 곳은 이 파일뿐(CLAUDE.md 2장). 단계 본문은 `stages/external.py`
의 일반 함수에 있고, 이 파일은 호출 시점만 정의.

    activate_jobs   센서 3초    시작된 Job 의 1단계 run 을 대기열로 · run 0건인 Job 은 종료
    dispatch_*      센서 3/10초 단계 · 사슬 밖 모듈마다 하나. REQUESTED run 을 컴포넌트로 전송
    sweep_runs      스케줄 10분 만료된 run 회수
    asset_events    센서 10초   끝난 단계를 에셋 실체화로 기록 · 시작된 Job 을 파티션으로 등록
    ardp/* × 6      에셋        Job 파티션 × 단계. 백필 시 실패한 run 에 새 시도를 열고 종료

완료 감지용 폴링 센서는 없음. 완료는 콜백이 알리고 다음 단계 run 도 콜백이 생성.
에셋은 실행하지 않고 기록 · 재개만 담당(`stages/assets.py`). 정상 종료는
`asset_events_sensor` 가 런 없이 실체화 이벤트로 기록하고, 백필 런은 실패한 run 에 새
시도를 열고 즉시 종료. 실제 전송은 `dispatch_*` 담당. 에셋 런이 컴포넌트 완료를 기다리며
실행 슬롯을 점유하지 않게 하기 위함(CLAUDE.md 3장).

`make ui` 에서 잡 11개 · 센서 10개 · 스케줄 1개 · 에셋 6개 표시(센서 · 스케줄 기본 STOPPED).
"""

from __future__ import annotations

import dagster as dg

from .stages import assets, external

#: op 실행 위치를 정하는 executor. run_launcher 는 런 단위, executor 는 op 단위 배치.
#: 로컬은 멀티프로세스로 충분. 선택은 Dagster 설정 담당이라 코드에서 분기하지 않음.
_executor = dg.multi_or_in_process_executor

# op 를 루프로 생성하지 않음. `dg.op(...)(fn)` 형태는 데코레이터가 소스에 남지 않아
# `tests/architecture/test_09_orchestrator_thinness.py` 의 검사가 대상을 찾지 못하고
# 통과하기 때문. 그래서 전송 op 8개를 각각 작성.
#
# op 의 `context` 에는 타입 미지정. `from __future__ import annotations` 로 주석이
# 문자열이 되어 Dagster 가 해석하지 못하고 정의 로드가 실패하기 때문.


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


# ── ② 단계별 전송. `PIPELINE` 여섯 단계 + 사슬 밖 둘(판 스냅샷 · 제안 가져오기) ──────
#
# 컴포넌트별 `pool` 로 동시 실행을 나누기 위해 여덟 개로 분리. 하나로 묶으면 가장 느린
# 컴포넌트가 나머지의 실행 슬롯까지 차지.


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


# ── 잡. op 1개를 감싸는 구조라 본문 1줄이 정상 ──────────────────────
# op 이름에 `_op` 를 붙이는 이유는 Dagster 가 op 이름과 잡 그래프 이름의 중복을 거부하기
# 때문. 중복이면 정의 로드 전체가 실패해 센서가 하나도 표시되지 않음.
# 본문이 2줄 이상이 되면 단계 순서가 생긴 것이므로 `stages/table.py` 의 `PIPELINE` 을 먼저 확인.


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


# ── 센서. 기본값 `STOPPED` ──────────────────────────────────────────
# `dagster dev` 기동만으로 실제 DB 의 자동 처리가 시작되지 않게 하기 위함.
# 켜는 명령은 `tools/dagsterctl.py sensor on`.
#
# 빈 대기열에는 런을 만들지 않음. 틱마다 빈 런이 쌓이면 런 이력에서 실제 작업을
# 구분할 수 없기 때문.

#: 센서 기본 최소 평가 주기(초).
_INTERVAL = 10
#: Job 시작 · 수집 전송 센서의 주기(초). 시작 버튼에서 수집 요청까지 거치는 두 센서만 단축.
#: 데몬 한 바퀴가 5초(dagster `MIN_INTERVAL_LOOP_TIME`)라 실제 간격의 하한은 5초.
#: 5 로 두면 경과 시간이 4.99초로 기록된 바퀴를 건너뛰어 10초가 되므로 5 미만 필요
#: (2026-11-09 개발서버 실측, 5초 설정에서 틱 19회 중 14회가 10초 간격).
_START_INTERVAL = 3

#: 아직 시작하지 않은 런 상태. 이 상태의 런이 있으면 새 런을 만들지 않음.
#: `STARTED` 는 제외. 프로세스가 죽은 런이 STARTED 로 남으면 그 잡이 영구히 건너뛰어지기
#: 때문. 누적만 막고 정지는 만들지 않는 것이 목적.
_NOT_YET_STARTED = [dg.DagsterRunStatus.QUEUED, dg.DagsterRunStatus.NOT_STARTED]
_ALREADY_WAITING = "이 잡의 런이 이미 대기열에 있다 — 쌓지 않는다"
#: `has_work` 가 거짓인 두 경우 — 대기열이 비었거나, 컴포넌트가 in-flight 상한까지 처리 중.
_NOTHING_TO_SEND = "보낼 수 있는 run 이 없다 — 대기열이 비었거나 in-flight 상한"


def _already_waiting(
    context: dg.SensorEvaluationContext | dg.ScheduleEvaluationContext, job
) -> bool:
    """이 잡의 미시작 런이 대기열에 있는지 여부.

    동시 실행 자리가 다 차면 센서 · 스케줄이 주기마다 런을 추가해 수백 개가 쌓임.
    대기 중인 런 하나가 다음 일을 똑같이 처리하므로 추가 불필요.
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


# 센서가 아닌 스케줄인 이유는 스윕이 일감 유무가 아니라 시간 경과로 도는 작업이기 때문.
# 대기열만 봐서는 만료 여부를 알 수 없음.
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


# ── 에셋 층. 기록과 재개 담당, 실행은 위의 센서 · 콜백 담당 ──────────
#
# 에셋 하나는 Job 파티션 × 단계의 결과 집합. 파일 단위 에셋은 파티션이 100만 단위가 되어
# 미사용. `deps` 는 `PIPELINE` 순서를 그대로 표현.
# 이름은 `{순번}_{컴포넌트}`. 그래프 노드 라벨이 키의 마지막 부분이라 모듈 이름을 붙이면
# 읽기 어렵고, 순번이 없으면 목록이 알파벳순으로 흩어지기 때문. domain-context 와 패키저가
# 두 번씩 나오므로 순번으로 구분(2026-09-07). 이름의 정본은 `stages/assets.asset_key` 이고
# 여기 적은 이름과의 일치는 `tests/unit/test_asset_layer.py` 가 검사.
#
# 본문이 두 줄이고 `if` 가 없는 이유는 `resume_stage` 가 목록을 반환하기 때문. 끝난
# 단계면 실체화 재료 1건, 아니면 빈 목록. 빈 목록이면 아무것도 실체화하지 않고 성공으로
# 끝나며(`output_required=False`) 뒤 단계는 건너뜀. 끝난 뒤의 실체화는
# `asset_events_sensor` 가 기록.
#
# 백필 선택 단위는 Job × 단계. 이미 성공한 파일은 다시 보내지 않고 FAILED run 만 새 시도를
# 받음. 성공 결과를 다시 계산하려면 새 Job 필요.

#: 파티션 키는 `job_id`. Job 이 `DRAFT` 를 벗어나면 `asset_events_sensor` 가 등록.
JOB_PARTITIONS = dg.DynamicPartitionsDefinition(name="ardp_jobs")

_GROUP = "ardp_pipeline"

# ── 버전. Dagster 가 실체화 이벤트의 시스템 태그로 읽음 ─────────────────
#
# 값은 `assets.Versions` 가 만들고(Dagster 를 모름), 태그 이름은 이 파일만 앎.
#   code_version   = 콜백이 보낸 컴포넌트 버전. 에셋 데코레이터의 정적 `code_version` 이
#                    아님. 작업은 컴포넌트가 했고 그 버전은 콜백 전에는 알 수 없기 때문.
#                    백필 런에서는 Dagster 가 정적 값을 먼저 기록하지만 이 태그가 덮어씀.
#   data_version   = 성공한 시도 집합의 지문(`assets.data_version`)
#   input_data_version/<앞 단계 키> = 앞 단계의 같은 지문. 앞 단계의 현재 data_version 과
#                    다르면 Dagster 가 입력 변경으로 표시.
# 태그 이름은 Dagster 의 `dagster/…` 시스템 태그(`dagster._core.definitions.data_version`).
_CODE_VERSION_TAG = "dagster/code_version"
_DATA_VERSION_TAG = "dagster/data_version"
_DATA_VERSION_IS_USER_PROVIDED_TAG = "dagster/data_version_is_user_provided"
_INPUT_DATA_VERSION_TAG = "dagster/input_data_version"


def _version_tags(versions: assets.Versions) -> dict[str, str]:
    """코드 버전 · 입력 데이터 버전 태그. `data_version` 은 호출부가 따로 기록."""
    tags: dict[str, str] = {}
    if versions.code is not None:
        tags[_CODE_VERSION_TAG] = versions.code
    for component_nm, module_nm, data in versions.upstream:
        key = dg.AssetKey(assets.asset_key(component_nm, module_nm)).to_user_string()
        tags[f"{_INPUT_DATA_VERSION_TAG}/{key}"] = data
    return tags


def _materialized(record: assets.Record) -> dg.MaterializeResult:
    """백필 런 안의 실체화. 런이 있으므로 Dagster 가 런 ID 와 함께 기록."""
    return dg.MaterializeResult(
        metadata=record.metadata,
        data_version=dg.DataVersion(record.versions.data),
        tags=_version_tags(record.versions),
    )


def _materialization(record: assets.Record) -> dg.AssetMaterialization:
    """센서가 런 없이 기록하는 실체화. 버전 태그를 모두 직접 지정."""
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

#: 백필 UI 에서 고를 이름 있는 에셋 잡. 없어도 Dagster 가 암묵 잡을 만들지만, 이름이 있어야
#: 런 이력에서 무엇을 실행했는지 식별 가능.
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
