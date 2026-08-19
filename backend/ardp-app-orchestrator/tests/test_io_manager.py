"""봉투가 **선언된 타입 그대로** 건너는가, 그리고 **작게** 건너는가.

이전 구조의 버그가 여기 있었다. `asdict()` 로 쓰고 `json.loads()` 로 읽어
dict 를 돌려줬는데, 받는 쪽 op 의 입력 선언은 `StepManifest` 였다.
파드를 나누는 순간에만 드러나는 종류의 어긋남이라 로컬에서는 영원히 안 보인다.

── 가짜가 «오브젝트 스토리지»에서 «봉투 보관소»로 바뀐 이유 ────────
ADR 0007 로 봉투가 오브젝트 스토리지에서 `dagster` DB 로 옮겼다. 봉투는 기록이
아니라 운반 수단이고, 운반 수단은 운반하는 쪽의 저장소에 둔다. 그래서 이 테스트의
가짜도 `MemoryObjectStore` 가 아니라 `MemoryHandoffStore` 다 —
**오케스트레이터는 오브젝트 스토리지를 아예 모른다.**
"""

from __future__ import annotations

import pytest

pytest.importorskip("dagster")

from ardp.app.orchestrator import io_manager as io_module  # noqa: E402
from ardp.app.orchestrator.io_manager import (  # noqa: E402
    MAX_ENVELOPE_BYTES,
    EnvelopeTooLarge,
    PointerIOManager,
)
from ardp.core.contract import ArtifactRef, StepManifest, digest_of  # noqa: E402


class MemoryHandoffStore:
    """`HandoffStore` 의 자리. 실물처럼 «없는 봉투»는 오류로 낸다."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], bytes] = {}

    def put(self, run_id: str, slot: str, body: bytes) -> None:
        self.rows[(run_id, slot)] = body

    def get(self, run_id: str, slot: str) -> bytes:
        if (run_id, slot) not in self.rows:
            raise KeyError(f"{run_id}/{slot}: 앞 단계의 봉투가 없다")
        return self.rows[(run_id, slot)]


@pytest.fixture
def store(monkeypatch) -> MemoryHandoffStore:
    """DB 없이 돈다. 실제 왕복은 tests/contract/test_handoff_store.py 가 본다."""
    memory = MemoryHandoffStore()
    monkeypatch.setattr(io_module.HandoffStore, "shared", classmethod(lambda cls, dsn=None: memory))
    return memory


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


def manifest(message: str = "") -> StepManifest:
    ref = ArtifactRef(
        kind="documents",
        uri="file:///fake/documents.jsonl",
        digest=digest_of(b"x"),
        record_count=10,
        produced_by="collect",
        run_id="run-1",
    )
    return StepManifest(
        external_id="run-1:collect",
        run_id="run-1",
        step="collect",
        outputs=(ref,),
        message=message,
    )


def test_envelope_round_trips_as_the_declared_type(store) -> None:
    io_manager = PointerIOManager()
    out, original = StubOutputContext(), manifest()

    io_manager.handle_output(out, original)
    restored = io_manager.load_input(StubInputContext(out))

    assert isinstance(restored, StepManifest), "봉투를 건넌 값이 dict 로 내려앉았다"
    assert isinstance(restored.outputs[0], ArtifactRef)
    assert restored.outputs[0].digest == original.outputs[0].digest
    assert restored.artifact_uri == original.artifact_uri


def test_envelope_carries_a_pointer_not_data(store) -> None:
    out = StubOutputContext()
    PointerIOManager().handle_output(out, manifest())
    assert out.metadata["handoff_bytes"] < MAX_ENVELOPE_BYTES


def test_metadata_carries_the_digest_not_just_the_uri(store) -> None:
    """uri 는 «어디 있나»까지만 답한다. 재실행이 같은 것을 만들었는지는 digest 가 답한다."""
    out = StubOutputContext()
    PointerIOManager().handle_output(out, manifest())
    assert digest_of(b"x") in out.metadata["outputs"]


def test_oversized_envelope_fails_loudly(store) -> None:
    """조용히 느려지는 대신 시끄럽게 실패한다."""
    fat = manifest(message="x" * (MAX_ENVELOPE_BYTES + 1))
    with pytest.raises(EnvelopeTooLarge):
        PointerIOManager().handle_output(StubOutputContext(), fat)
