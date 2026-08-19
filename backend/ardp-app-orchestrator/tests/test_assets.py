"""자산이 «요청만» 하는지, 그리고 **요청에 입력이 실려 있는지** 확인한다.

여기서 검증하는 것은 산출물의 «내용»이 아니다. 그것은 담당 컴포넌트의 책임이고
그쪽 테스트가 본다. 여기서는 두 가지만 본다.

  1. 누구에게 무엇을 어떤 순서로 요청했는가
  2. **앞 단계의 산출물이 요청에 실려 갔는가**

(2)가 없으면 자산 그래프의 간선과 실제 데이터 의존이 갈릴 수 있고,
갈린 채로도 파이프라인은 «돌아간다». 그래서 계보가 조용히 추정이 된다.

── 지금 자산이 하나뿐인 이유 ────────────────────────────────────────
`extracted_chunks` · `domain_analyses` · `governance_decisions` · `curated_bundle` ·
`ai_ready_dataset` 를 검사하던 테스트가 여기 있었다. 그 자산들은 담당 컴포넌트가
없어 `assets/document.py` 에서 «주석으로» 대기 중이다 (ADR 0005 의 빈 담당표).

**없는 자산을 검사하는 테스트는 검사가 아니다.** 자산이 켜질 때 그 자산의 검사도
같이 켠다 — 지금 이 파일이 짧다는 사실 자체가 「무엇이 아직 안 붙었나」를 말한다.
(2)는 `ops` 단위로 아래에서 계속 검증된다.
"""

from __future__ import annotations

import dagster as dg
import pytest

pytest.importorskip("dagster")

from ardp.app.orchestrator import ops  # noqa: E402
from ardp.app.orchestrator.assets import document  # noqa: E402

PARTITION = "2026-08-01|handbook"


def test_root_asset_forwards_step_and_partition(ardp, dispatcher) -> None:
    context = dg.build_asset_context(partition_key=PARTITION)
    result = document.raw_documents(context, ardp)

    assert dispatcher.calls == [("collect", PARTITION)]
    assert dispatcher.requests[0].inputs == ()  # 수집은 입력이 없다
    assert result.artifact_uri.startswith("file://")


def test_asset_returns_a_pointer_not_data(ardp, dispatcher) -> None:
    """봉투에 데이터가 실리면 IOManager 상한에 걸린다. 여기서 먼저 막는다."""
    context = dg.build_asset_context(partition_key=PARTITION)
    result = document.raw_documents(context, ardp)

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


def test_operation_version_comes_from_the_resource(ardp, dispatcher) -> None:
    """연산 버전이 op 안에 상수로 박히면 산출물의 기록과 어긋난다."""
    context = dg.build_asset_context(partition_key=PARTITION)
    document.raw_documents(context, ardp)
    assert dispatcher.requests[0].operation_version == "1"


def test_downstream_step_carries_upstream_artifacts(ardp, dispatcher) -> None:
    """**간선이 그려졌으면 참조도 같이 가야 한다.**

    자산이 아직 하나뿐이라 op 수준에서 확인한다 — 검사하는 규칙은 같다.
    """
    context = dg.build_asset_context(partition_key=PARTITION)
    collected = document.raw_documents(context, ardp)
    ops._invoke(context, ardp, ops.StepName.PARSE, collected)

    parse = dispatcher.requests[-1]
    assert parse.step == "parse"
    assert [ref.kind for ref in parse.inputs] == ["documents"]
    assert parse.inputs[0].digest == collected.outputs[0].digest


def test_a_step_with_two_upstreams_carries_both(ardp, dispatcher) -> None:
    """`analyze_relations` 는 청크와 의미를 «둘 다» 받는다 — 하나만 실리면 계보가 끊긴다."""
    context = dg.build_asset_context(partition_key=PARTITION)
    collected = document.raw_documents(context, ardp)
    chunked = ops._invoke(context, ardp, ops.StepName.CHUNK, collected)
    semantics = ops._invoke(context, ardp, ops.StepName.ANALYZE_SEMANTICS, chunked)

    ops._invoke(context, ardp, ops.StepName.ANALYZE_RELATIONS, chunked, semantics)

    relations = dispatcher.requests[-1]
    assert [ref.kind for ref in relations.inputs] == ["chunks", "semantics"]
