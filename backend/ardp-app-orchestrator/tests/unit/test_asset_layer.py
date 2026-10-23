"""에셋 층 — 기록하고 재개한다. **실행하지도 기다리지도 않는다.**

세 가지를 엔진 «없이», 그리고 배선 한 겹은 엔진 «으로» 확인한다.

  ① `poll` 이 커서로 「새로 끝난 단계」를 한 번씩만 낸다 — 동시각 상한 잘림도
  ② `resume_stage` 가 빈 목록을 주면 백필 런은 «성공»으로 끝나고 실체화가 없다.
     재료를 주면 그 파티션이 실체화된다 (`output_required=False` 의 실체)
  ③ `asset_events_sensor` 는 런을 띄우지 않고 실체화 이벤트와 파티션 등록만 낸다

에셋 다섯이 표(`PIPELINE`)와 같은 순서로 이어져 있는지도 여기서 본다 —
배선을 손으로 다섯 번 적으므로 표와 어긋날 수 있는 자리다.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import dagster as dg
from ardp_app_orchestrator import definitions
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages import assets
from ardp_app_orchestrator.stages.table import PIPELINE
from dagster import DagsterInstance

T0 = datetime(2026, 9, 7, 12, 0, tzinfo=UTC)


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


# ── 배선이 표를 그대로 그린다 ────────────────────────────────────────


def test_the_five_assets_follow_the_pipeline_table_in_order() -> None:
    keys = [dg.AssetKey(assets.asset_key(s.component_nm, s.module_nm)) for s in PIPELINE]
    graph = definitions.defs.resolve_asset_graph()

    assert set(graph.get_all_asset_keys()) == set(keys), "에셋이 표와 다르다"
    for before, after in zip(keys, keys[1:], strict=False):
        assert graph.get(after).parent_keys == {before}, f"{after} 의 앞이 {before} 가 아니다"
    assert graph.get(keys[0]).parent_keys == set(), "1단계에 부모가 있다"


def test_shared_container_keeps_existing_materialization_history() -> None:
    graph = definitions.defs.resolve_asset_graph()
    with DagsterInstance.ephemeral() as instance:
        for component, module, persisted_key in (
            ("ardp-domain-context-semantic", "semantic_analysis", "3_ardp_domain_context_semantic"),
            ("ardp-domain-context-relation", "relation_analysis", "4_ardp_domain_context_relation"),
        ):
            old_key = dg.AssetKey(["ardp", persisted_key])
            instance.report_runless_asset_event(
                dg.AssetMaterialization(asset_key=old_key, partition="42")
            )
            current_key = dg.AssetKey(assets.asset_key(component, module))
            assert current_key in graph.get_all_asset_keys()
            event = instance.get_latest_materialization_event(current_key)
            assert event is not None, "컨테이너 통합 후에도 기존 단계 이력을 조회해야 한다"
            assert event.asset_materialization.partition == "42"


def test_every_asset_is_partitioned_by_job_and_optional() -> None:
    """파티션은 job_id 이고, 실체화는 «선택»이다 — 재개만 하고 끝나는 런이 실패가 아니다."""
    for asset in definitions.PIPELINE_ASSETS:
        assert asset.partitions_def is definitions.JOB_PARTITIONS
        for spec in asset.op.output_defs:
            assert spec.is_required is False, f"{asset.key}: 빈 런이 실패가 된다"


# ── ① poll — 커서 ────────────────────────────────────────────────────


class _PollRepo:
    def __init__(self, jobs, stages) -> None:
        self.jobs, self.stages = jobs, stages
        self.asked: list = []

    def jobs_started_since(self, since, *, limit):
        self.asked.append(("jobs", since))
        return [(j, t) for j, t in self.jobs if since is None or t >= _parse(since)]

    def stages_completed_since(self, since, *, limit):
        self.asked.append(("stages", since))
        return [s for s in self.stages if since is None or s["done_at"] >= _parse(since)]

    #: 업스트림 지문 — 앞 단계의 성공한 시도. 여기서는 카탈로그 한 줄과 빈 목록.
    def module(self, component_nm, module_nm):
        return SimpleNamespace(module_id=3)

    def completed_runs_in_stage(self, job_id, module_id):
        return []


def _parse(value):
    return value if isinstance(value, datetime) else datetime.fromisoformat(value)


def _stage(job_id: int, module_id: int, done_at: datetime, uris=("s3://a/x",)) -> dict:
    return {
        "job_id": job_id,
        "module_id": module_id,
        "component_nm": "ardp-extractor",
        "module_nm": "main",
        "runs": len(uris),
        "output_uris": list(uris),
        "versions": ["0.2.0"],
        "attempts": [(f"r{i}", 1, "0.2.0") for i in range(len(uris))],
        "done_at": done_at,
    }


def _wire(monkeypatch, repo: _PollRepo) -> None:
    @contextmanager
    def fake_connect(dsn):
        yield object()

    monkeypatch.setattr(assets, "OrchestratorSettings", _settings)
    monkeypatch.setattr(assets, "connect", fake_connect)
    monkeypatch.setattr(assets, "Transitions", lambda conn: repo)


def test_poll_reports_each_finished_stage_once_across_cursors(monkeypatch) -> None:
    repo = _PollRepo(
        jobs=[(1, T0), (2, T0 + timedelta(minutes=1))],
        stages=[_stage(1, 4, T0 + timedelta(minutes=5)), _stage(2, 4, T0 + timedelta(minutes=9))],
    )
    _wire(monkeypatch, repo)

    first = assets.poll(None)
    assert first.jobs == (1, 2)
    assert [(s.done.job_id, s.done.runs) for s in first.stages] == [(1, 1), (2, 1)]

    #: 다음 주기 — 아무것도 새로 안 끝났다. `>=` 라 마지막 단계가 다시 보이지만 `keys` 가 거른다.
    second = assets.poll(first.cursor)
    assert second.stages == (), "같은 단계를 두 번 기록한다"

    #: 그 뒤에 하나 더 끝났다.
    repo.stages.append(_stage(3, 4, T0 + timedelta(minutes=12)))
    third = assets.poll(second.cursor)
    assert [s.done.job_id for s in third.stages] == [3]


def test_poll_skips_the_policy_snapshot_but_moves_past_it(monkeypatch) -> None:
    """판 스냅샷은 표 밖의 단계라 에셋이 없다. 거기서 멈추면 뒤의 단계가 영영 안 기록된다."""
    policy = {
        **_stage(1, 9, T0 + timedelta(minutes=1)),
        "component_nm": "ardp-governance",
        "module_nm": "policy_snapshot",
    }
    repo = _PollRepo(jobs=[], stages=[policy])
    _wire(monkeypatch, repo)

    first = assets.poll(None)
    assert first.stages == ()

    repo.stages.append(_stage(1, 4, T0 + timedelta(minutes=5)))
    assert [s.done.job_id for s in assets.poll(first.cursor).stages] == [1]


def test_poll_survives_a_cursor_of_another_shape(monkeypatch) -> None:
    """옛 커서(문자열)나 깨진 커서는 «처음부터»다 — 두 번 기록해도 해가 없다."""
    repo = _PollRepo(jobs=[], stages=[_stage(1, 4, T0)])
    _wire(monkeypatch, repo)

    assert [s.done.job_id for s in assets.poll("not-json").stages] == [1]


def test_metadata_carries_pointers_and_bounds_the_sample() -> None:
    many = tuple(f"s3://ardp/job/1/4/r{i}/a.json" for i in range(assets.SAMPLE + 5))
    done = assets.StageDone(1, "ardp-extractor", "main", len(many), many, ("0.2.0",), T0)

    meta = assets.metadata_of(done, _settings())

    assert meta["output_uri"] is None, "run 이 여럿인데 대표 산출물을 하나로 꾸몄다"
    assert len(meta["output_uris_sample"]) == assets.SAMPLE and meta["output_uris_truncated"]
    assert meta["runs_url"].startswith("http://orchestrator.test:3071/jobs/1/runs")

    single = assets.StageDone(1, "ardp-packager", "bundling", 1, many[:1], (), T0)
    assert assets.metadata_of(single, _settings())["output_uri"] == many[0]


# ── 버전 — 어느 코드가, 어느 입력에서, 이 결과를 냈나 ─────────────────


def test_data_version_is_a_fingerprint_of_the_successful_attempts() -> None:
    a = [("r1", 1, "0.2.0"), ("r2", 1, "0.2.0")]
    assert assets.data_version(a) == assets.data_version(list(reversed(a))), (
        "순서에 따라 값이 다르다"
    )
    assert assets.data_version(a) != assets.data_version(
        [("r1", 2, "0.2.0"), ("r2", 1, "0.2.0")]
    ), "재시도가 새 시도로 성공했는데 지문이 같다"
    assert assets.data_version(a) != assets.data_version(
        [("r1", 1, "0.3.0"), ("r2", 1, "0.2.0")]
    ), "다른 버전이 처리했는데 지문이 같다"
    assert assets.data_version([("r1", 1, None)]) == assets.data_version([("r1", 1, "")])


def test_code_version_is_what_the_callbacks_reported() -> None:
    assert assets.code_version(("0.2.0",)) == "0.2.0"
    assert assets.code_version(("0.3.0", "0.2.0", "0.3.0")) == "0.2.0+0.3.0"
    assert assets.code_version(()) is None, "콜백이 안 실었는데 버전을 지어낸다"


def test_versions_point_at_the_previous_stage_only_when_there_is_one() -> None:
    first = assets.StageDone(
        1, "ardp-connector", "main", 1, ("s3://a",), ("0.1.0",), T0, (("r1", 1, "0.1.0"),)
    )
    assert assets.versions_of(first, upstream=[("x", 1, None)]).upstream == (), (
        "1단계에 입력 버전이 붙는다"
    )

    second = assets.StageDone(
        1, "ardp-extractor", "main", 1, ("s3://b",), ("0.2.0",), T0, (("r2", 1, "0.2.0"),)
    )
    v = assets.versions_of(second, upstream=[("r1", 1, "0.1.0")])
    assert v.code == "0.2.0" and v.data == assets.data_version([("r2", 1, "0.2.0")])
    assert v.upstream == (("ardp-connector", "main", assets.data_version([("r1", 1, "0.1.0")])),)
    assert assets.versions_of(second, upstream=()).upstream == (), (
        "앞 단계 시도를 모르는데 지문을 꾸민다"
    )


# ── ② 백필 런 — 재개만 하고 끝난다 ──────────────────────────────────


def _materialize(monkeypatch, outcome: list[dict], partition: str = "7"):
    instance = DagsterInstance.ephemeral()
    instance.add_dynamic_partitions(definitions.JOB_PARTITIONS.name, [partition])
    calls: list[tuple] = []

    def fake_resume(component_nm, module_nm, *, job_id, backfill_engine_run_id):
        calls.append((component_nm, module_nm, job_id))
        return outcome

    monkeypatch.setattr(assets, "resume_stage", fake_resume)
    result = dg.materialize(
        [definitions.connector_main, definitions.extractor_main],
        partition_key=partition,
        instance=instance,
    )
    return result, calls


def _record(
    job_id: int = 7, component_nm: str = "ardp-extractor", module_nm: str = "main"
) -> assets.Record:
    done = assets.StageDone(
        job_id,
        component_nm,
        module_nm,
        3,
        ("s3://a", "s3://b", "s3://c"),
        ("0.2.0",),
        T0,
        (("r1", 1, "0.2.0"), ("r2", 2, "0.2.0"), ("r3", 1, "0.2.0")),
    )
    return assets.record_of(done, _settings(), upstream=[("p1", 1, "0.1.0")])


def test_a_backfill_that_only_reopens_work_succeeds_without_materializing(monkeypatch) -> None:
    result, calls = _materialize(monkeypatch, outcome=[])

    assert result.success, "재개만 한 런이 실패로 남는다 — 사람이 매번 빨간 런을 본다"
    assert result.get_asset_materialization_events() == []
    assert calls[0] == ("ardp-connector", "main", 7)


def test_a_finished_stage_materializes_its_partition(monkeypatch) -> None:
    result, _ = _materialize(monkeypatch, outcome=[_record()])

    events = result.get_asset_materialization_events()
    assert {e.asset_key.to_user_string() for e in events} == {
        "ardp/1_ardp_connector",
        "ardp/2_ardp_extractor",
    }
    assert all(e.partition == "7" for e in events)


def test_a_backfill_materialization_carries_our_versions_not_the_engines(monkeypatch) -> None:
    """code_version 은 컴포넌트 버전, data_version 은 시도의 지문 — 엔진이 계산한 값이 아니다."""
    record = _record()
    result, _ = _materialize(monkeypatch, outcome=[record])

    (event,) = [
        e
        for e in result.get_asset_materialization_events()
        if e.asset_key.path[-1] == "2_ardp_extractor"
    ]
    tags = event.step_materialization_data.materialization.tags
    assert tags["dagster/data_version"] == record.versions.data
    assert tags["dagster/code_version"] == "0.2.0"
    assert (
        tags["dagster/input_data_version/ardp/1_ardp_connector"] == record.versions.upstream[0][2]
    )
    assert dg.DataProvenance.from_tags(tags).is_user_provided


# ── ③ 센서 — 런 없이 기록한다 ───────────────────────────────────────


def test_the_sensor_emits_events_and_partitions_without_a_run(monkeypatch) -> None:
    record = _record()
    monkeypatch.setattr(assets, "OrchestratorSettings", _settings)
    monkeypatch.setattr(assets, "poll", lambda cursor: assets.Poll((7,), (record,), "next"))

    result = definitions.asset_events_sensor.evaluate_tick(
        dg.build_sensor_context(instance=DagsterInstance.ephemeral())
    )

    assert result.run_requests in (None, []), "센서가 런을 띄운다 — 기록은 런 없이 한다"
    (event,) = result.asset_events
    assert event.asset_key.to_user_string() == "ardp/2_ardp_extractor"
    assert event.partition == "7"
    assert event.tags["dagster/data_version"] == record.versions.data
    assert event.tags["dagster/code_version"] == "0.2.0"
    assert (
        event.tags["dagster/input_data_version/ardp/1_ardp_connector"]
        == record.versions.upstream[0][2]
    )
    assert dg.DataProvenance.from_tags(event.tags).is_user_provided, (
        "런 없는 실체화의 계보를 엔진이 못 읽는다"
    )
    assert result.cursor == "next"
    (request,) = result.dynamic_partitions_requests
    assert request.partition_keys == ["7"]


def test_the_sensor_skips_when_nothing_finished(monkeypatch) -> None:
    monkeypatch.setattr(assets, "poll", lambda cursor: assets.Poll((), (), cursor or ""))

    result = definitions.asset_events_sensor.evaluate_tick(
        dg.build_sensor_context(instance=DagsterInstance.ephemeral())
    )

    assert result.skip_message, "빈 주기에 빈 결과를 낸다 — 런 이력이 잡음으로 찬다"
