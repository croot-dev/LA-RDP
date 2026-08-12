"""계약 코덱 — **직렬화가 한 벌이라는 주장의 검증.**

같은 `StepManifest` 가 오브젝트 스토리지·stdout 리포트·오케스트레이터 봉투를 지난다.
세 곳이 각자 dict 를 만들면 어느 하나가 조용히 달라지고, 그때 계보가 끊긴다.
"""

from __future__ import annotations

import json

import pytest

from ardp.core.contract import (
    ArtifactRef,
    OperationManifest,
    StepManifest,
    StepName,
    StepRequest,
    digest_of,
    from_dict,
    to_dict,
)


def ref(kind: str = "chunks") -> ArtifactRef:
    return ArtifactRef(
        kind=kind,
        uri=f"file:///x/{kind}.jsonl",
        digest=digest_of(kind.encode()),
        record_count=3,
        produced_by="chunk",
        run_id="run-1",
    )


def test_round_trip_restores_nested_dataclasses() -> None:
    manifest = StepManifest(
        external_id="run-1:chunk",
        run_id="run-1",
        step=StepName.CHUNK.value,
        outputs=(ref(),),
        operation=OperationManifest(
            operation_id="op-1",
            step=StepName.CHUNK.value,
            operation_version="1",
            engine_digest="abc",
            started_at="t0",
            ended_at="t1",
            inputs=(ref("parsed"),),
            outputs=(ref(),),
        ),
    )
    restored = from_dict(StepManifest, json.loads(json.dumps(to_dict(manifest))))

    assert isinstance(restored, StepManifest)
    assert isinstance(restored.outputs[0], ArtifactRef)
    assert isinstance(restored.operation, OperationManifest)
    assert isinstance(restored.operation.inputs[0], ArtifactRef)
    assert restored == manifest


def test_artifact_ref_refuses_to_exist_without_a_target() -> None:
    with pytest.raises(ValueError):
        ArtifactRef(kind="chunks", uri="", digest=digest_of(b"x"))


def test_artifact_ref_refuses_a_non_digest() -> None:
    with pytest.raises(ValueError):
        ArtifactRef(kind="chunks", uri="file:///x", digest="deadbeef")


def test_step_request_validates_the_step_name_at_construction() -> None:
    """오타가 실행 시점까지 살아남으면 «어긋난 채로 도는» 파이프라인이 된다."""
    with pytest.raises(ValueError):
        StepRequest(run_id="r", step="analyse_semantics")


def test_step_names_are_the_single_source_of_truth() -> None:
    from ardp.core.pipeline.steps import HANDLERS, STEP_INPUTS

    assert set(HANDLERS) == set(StepName), "단계 이름과 구현 표가 어긋났다"
    assert set(STEP_INPUTS) == set(StepName), "단계 이름과 의존 표가 어긋났다"
