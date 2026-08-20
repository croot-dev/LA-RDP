"""Vertical Slice — **문서 한 벌이 원천에서 AI Ready DataPack 까지 간다.**

이 파일이 초록이면 다음이 동시에 참이다.

    커넥터가 원본 해시를 남겼다          → provenance 가 뿌리에서 시작한다
    단계마다 아티팩트가 내려앉았다        → 계보가 사후 추정이 아니다
    거버넌스가 근거와 함께 판정했다       → 「왜 이렇게 됐어?」에 답이 있다
    팩이 구획 digest 로 봉인되었다        → 받는 쪽이 혼자 무결성을 확인한다
    출력에서 원본까지 접힌다              → 「원본까지 돌아갈 수 있어?」에 답이 있다

인프라가 하나도 필요 없다는 점이 중요하다. 슬라이스를 돌리는 데 마찰이 있으면
그 슬라이스는 결국 «가끔 도는 것»이 되고, 그러면 회귀를 못 잡는다.
"""

from __future__ import annotations

import json

import pytest
from ardp.core.contract import ArtifactKind, StepName, from_dict
from ardp.core.pipeline import PipelineError, plan_request, run
from ardp.packager.contract import DataPackManifest


@pytest.fixture(scope="module")
def result(ctx):
    return run(ctx, partition="2026-08-01|handbook")


def test_every_step_ran_in_order(result) -> None:
    assert [m.step for m in result.manifests] == [s.value for s in StepName.sequence()]
    assert all(m.status == "succeeded" for m in result.manifests)


def test_partition_narrows_collection(ctx, result) -> None:
    """파티션이 이름표가 아니라 «재처리 단위»인지. 전량을 훑으면 백필이 성립하지 않는다."""
    collected = result.manifest_of(StepName.COLLECT)
    documents = _read(ctx, collected.output_of(ArtifactKind.DOCUMENTS.value))
    assert documents, "수집이 비었다"
    assert {d["labels"]["source"] for d in documents} == {"handbook"}


def test_every_artifact_is_content_addressed(ctx, result) -> None:
    """digest 가 없으면 「그때 그 산출물인가」에 답할 수 없다."""
    for manifest in result.manifests:
        for ref in manifest.outputs:
            assert ref.digest.startswith("sha256:")
            _read_raw(ctx, ref)  # digest 검증을 «통과»해야 읽힌다


def test_tampered_artifact_is_refused(ctx, result) -> None:
    """참조가 가리키는 것과 저장소에 있는 것이 다르면 조용히 넘어가지 않는다."""
    from ardp.core.pipeline.artifacts import ArtifactIntegrityError, ArtifactStore

    store = ctx.get("object")
    ref = result.manifest_of(StepName.CHUNK).output_of(ArtifactKind.CHUNKS.value)
    original = store.get_bytes(store.key_for(ref.uri))
    store.put_bytes(store.key_for(ref.uri), original + b'{"chunk_id":"injected"}\n')
    try:
        with pytest.raises(ArtifactIntegrityError):
            ArtifactStore(store).read(ref)
    finally:
        store.put_bytes(store.key_for(ref.uri), original)


def test_governance_decided_with_a_rationale(ctx, result) -> None:
    decisions = _read(ctx, result.manifest_of(StepName.GOVERN).output_of("decisions"))
    assert decisions
    assert all(d["rule_id"] and d["rationale"] for d in decisions)
    assert all(d["policy_version"] != "unloaded" for d in decisions)


def test_datapack_seals_every_declared_section(ctx, result) -> None:
    pack, document = _pack(ctx, result)
    declared = set(ctx.product.envelope["sections"])
    assert declared <= set(pack.sections), f"봉인되지 않은 구획: {declared - set(pack.sections)}"
    for name, digest in pack.sections.items():
        assert digest.startswith("sha256:")
        assert name in document, f"매니페스트가 없는 구획을 가리킨다: {name}"


def test_datapack_carries_provenance_lineage_and_execution(ctx, result) -> None:
    pack, _ = _pack(ctx, result)
    assert pack.provenance, "출처가 비어 있다"
    assert all(p.source_hash.startswith("sha256:") for p in pack.provenance)
    assert {e.step for e in pack.lineage} >= {"collect", "chunk", "embed", "govern"}
    assert all(e.engine_digest for e in pack.execution)
    assert any(e.model_version for e in pack.execution), "모델 버전이 하나도 기록되지 않았다"


def test_output_folds_back_to_the_original_source(ctx, result) -> None:
    """**제품의 주장 그 자체.** 이 검사가 깨지면 계보는 장식이다."""
    pack, _ = _pack(ctx, result)
    embed_edge = next(e for e in pack.lineage if e.step == StepName.EMBED.value)
    path = [e.step for e in pack.trace(embed_edge.output_digests[0])]
    assert path == ["embed", "chunk", "parse", "collect"]


def test_same_input_artifact_reproduces_the_same_output(ctx) -> None:
    """**같은 입력 → 같은 출력.** 결정적 구현에서 이것이 깨지면 재현성 주장이 성립하지 않는다.

    ── 수집을 «비교 대상에서 빼는» 이유 ───────────────────────────────
    `collected_at` 은 파이프라인이 만든 값이 아니라 «그때 받았다»는 사실이다.
    그래서 같은 파일을 두 번 수집하면 산출물 digest 가 달라지는 것이 **정상이다** —
    수집은 재현 대상이 아니라 사건이다.

    재현성이 요구되는 곳은 그 뒤부터다. 그래서 첫 실행의 수집 산출물을 «그대로»
    두 번째 실행의 입력으로 넘기고, 이후 단계가 같은 것을 내는지 본다.
    이렇게 짜면 결정성과 «명시적 입력 계약»이 한 번에 검증된다 —
    참조를 넘길 수 없는 구조였다면 이 테스트 자체를 쓸 수 없다.
    """
    from ardp.core.contract import StepRequest
    from ardp.core.pipeline import execute, new_run_id

    partition = "2026-08-01|reports"
    first = run(ctx, partition=partition)

    replay, previous = new_run_id(), first.manifest_of(StepName.COLLECT)
    reproduced = {}
    for step in (StepName.PARSE, StepName.CHUNK, StepName.EMBED):
        previous = execute(
            ctx,
            StepRequest(
                run_id=replay,
                step=step.value,
                partition=partition,
                inputs=tuple(previous.outputs),
                operation_version="1",
            ),
        )
        reproduced[step.value] = previous.outputs[0].digest

    assert reproduced == {
        step.value: first.manifest_of(step).outputs[0].digest
        for step in (StepName.PARSE, StepName.CHUNK, StepName.EMBED)
    }


def test_a_step_cannot_run_without_its_inputs(ctx) -> None:
    """입력이 없는데 «어떻게든» 도는 단계가 있으면 의존이 암묵적이라는 뜻이다."""
    with pytest.raises(PipelineError):
        plan_request(ctx, StepName.EMBED, "run-that-never-happened")


def _read(ctx, ref):
    from ardp.core.pipeline.artifacts import ArtifactStore

    return ArtifactStore(ctx.get("object")).read(ref)


def _read_raw(ctx, ref):
    from ardp.core.pipeline.artifacts import ArtifactStore

    return ArtifactStore(ctx.get("object")).read_raw(ref)


def _pack(ctx, result):
    ref = result.manifest_of(StepName.PACKAGE).output_of(ArtifactKind.DATAPACK.value)
    document = json.loads(_read_raw(ctx, ref).decode("utf-8"))
    return from_dict(DataPackManifest, document["manifest"]), document
