"""자산이 «요청만» 하는지, 그리고 **요청에 입력이 실려 있는지** 확인한다.

여기서 검증하는 것은 산출물의 «내용»이 아니다. 그것은 엔진의 책임이고
엔진 테스트가 본다. 여기서는 두 가지만 본다.

  1. 누구에게 무엇을 어떤 순서로 요청했는가
  2. **앞 단계의 산출물이 요청에 실려 갔는가** ← 이전 구조에는 없던 검사

(2)가 없으면 자산 그래프의 간선과 실제 데이터 의존이 갈릴 수 있고,
갈린 채로도 파이프라인은 «돌아간다». 그래서 계보가 조용히 추정이 된다.
"""

from __future__ import annotations

import dagster as dg
import pytest

pytest.importorskip("dagster")

from ardp.app.orchestrator.assets import document  # noqa: E402

PARTITION = "2026-08-01|handbook"


def test_root_asset_forwards_step_and_partition(ardp, runner) -> None:
    context = dg.build_asset_context(partition_key=PARTITION)
    result = document.raw_documents(context, ardp)

    assert runner.calls == [("collect", PARTITION)]
    assert runner.requests[0].inputs == ()  # 수집은 입력이 없다
    assert result.artifact_uri.startswith("file://")


def test_downstream_asset_carries_upstream_artifacts(ardp, runner) -> None:
    """**이전 구조가 놓친 것.** 간선이 그려졌으면 참조도 같이 가야 한다."""
    context = dg.build_asset_context(partition_key=PARTITION)
    upstream = document.raw_documents(context, ardp)
    document.governance_decisions(context, ardp, upstream)

    govern = runner.requests[-1]
    assert govern.step == "govern"
    assert [ref.kind for ref in govern.inputs] == ["documents"]
    assert govern.inputs[0].digest == upstream.outputs[0].digest


def test_asset_returns_a_pointer_not_data(ardp, runner) -> None:
    """봉투에 데이터가 실리면 IOManager 상한에 걸린다. 여기서 먼저 막는다."""
    context = dg.build_asset_context(partition_key=PARTITION)
    upstream = document.raw_documents(context, ardp)
    result = document.ai_ready_dataset(context, ardp, upstream)

    assert set(vars(result)) <= {
        "external_id",
        "run_id",
        "step",
        "status",
        "partition",
        "outputs",
        "operation",
        "message",
    }


def test_operation_version_comes_from_configuration(ardp, runner) -> None:
    """연산 버전이 op 안에 상수로 박히면 산출물의 기록과 어긋난다."""
    context = dg.build_asset_context(partition_key=PARTITION)
    document.raw_documents(context, ardp)
    assert runner.requests[0].operation_version == "1"


def test_embedding_contract_check_compares_declared_and_actual(ardp, runner) -> None:
    assert document.embedding_contract_holds(ardp).passed

    runner.report["embedding"]["dimension"] = 768
    assert not document.embedding_contract_holds(ardp).passed


def test_production_readiness_check_fails_when_ports_are_bypassed(ardp, runner) -> None:
    runner.report["production_ready"] = False
    runner.report["bypassed_ports"] = ["ExtractorPort"]
    assert not document.dataset_is_production_ready(ardp).passed
