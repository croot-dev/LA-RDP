"""봉투가 **선언된 타입 그대로** 건너는가.

이전 구조의 버그가 여기 있었다. `asdict()` 로 쓰고 `json.loads()` 로 읽어
dict 를 돌려줬는데, 받는 쪽 op 의 입력 선언은 `StepResult` 였다.
파드를 나누는 순간에만 드러나는 종류의 어긋남이라 로컬에서는 영원히 안 보인다.
"""

from __future__ import annotations

import pytest

pytest.importorskip("dagster")

from ardp.app.orchestrator.io_manager import (  # noqa: E402
    MAX_ENVELOPE_BYTES,
    EnvelopeTooLarge,
    PointerIOManager,
)
from ardp.core.contract import ArtifactRef, StepManifest, digest_of  # noqa: E402


class MemoryObjectStore:
    def __init__(self) -> None:
        self.blobs: dict[str, bytes] = {}

    def put_bytes(self, key: str, data: bytes) -> str:
        self.blobs[key] = data
        return f"file:///memory/{key}"

    def get_bytes(self, key: str) -> bytes:
        return self.blobs[key]


class StubArdp:
    def __init__(self) -> None:
        self.object_store = MemoryObjectStore()


class StubOutputContext:
    def __init__(self) -> None:
        self.run_id, self.step_key, self.name = "run-1", "raw_documents", "result"
        self.asset_key = None
        self.metadata: dict = {}

    def add_output_metadata(self, payload: dict) -> None:
        self.metadata.update(payload)


class StubInputContext:
    def __init__(self, upstream: StubOutputContext) -> None:
        self.upstream_output = upstream


def manifest(record_count: int = 10) -> StepManifest:
    ref = ArtifactRef(
        kind="documents",
        uri="file:///fake/documents.jsonl",
        digest=digest_of(b"x"),
        record_count=record_count,
        produced_by="collect",
        run_id="run-1",
    )
    return StepManifest(external_id="run-1:collect", run_id="run-1", step="collect", outputs=(ref,))


def test_envelope_round_trips_as_the_declared_type() -> None:
    ardp = StubArdp()
    io_manager = PointerIOManager(ardp=ardp)
    out, original = StubOutputContext(), manifest()

    io_manager.handle_output(out, original)
    restored = io_manager.load_input(StubInputContext(out))

    assert isinstance(restored, StepManifest), "봉투를 건넌 값이 dict 로 내려앉았다"
    assert isinstance(restored.outputs[0], ArtifactRef)
    assert restored.outputs[0].digest == original.outputs[0].digest
    assert restored.artifact_uri == original.artifact_uri


def test_envelope_carries_a_pointer_not_data() -> None:
    ardp = StubArdp()
    out = StubOutputContext()
    PointerIOManager(ardp=ardp).handle_output(out, manifest())
    assert out.metadata["handoff_bytes"] < MAX_ENVELOPE_BYTES


def test_oversized_envelope_fails_loudly() -> None:
    """조용히 느려지는 대신 시끄럽게 실패한다."""
    ardp = StubArdp()
    fat = manifest()
    fat = StepManifest(
        external_id=fat.external_id,
        run_id=fat.run_id,
        step=fat.step,
        outputs=fat.outputs,
        message="x" * (MAX_ENVELOPE_BYTES + 1),
    )
    with pytest.raises(EnvelopeTooLarge):
        PointerIOManager(ardp=ardp).handle_output(StubOutputContext(), fat)
