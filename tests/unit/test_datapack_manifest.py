"""DataPack — **「원본까지 돌아갈 수 있어?」를 자료구조 수준에서 검증한다.**"""

from __future__ import annotations

from ardp.packager.contract import DataPackManifest, LineageEdge


def pack() -> DataPackManifest:
    return DataPackManifest(
        pack_id="pack-1",
        product="ardp",
        product_version="1.0",
        customer="_default",
        run_id="run-1",
        partition=None,
        created_at="t",
        lineage=(
            LineageEdge("op-collect", "collect", (), ("sha256:doc",)),
            LineageEdge("op-chunk", "chunk", ("sha256:doc",), ("sha256:chunk",)),
            LineageEdge("op-embed", "embed", ("sha256:chunk",), ("sha256:vec",)),
            LineageEdge("op-other", "govern", ("sha256:chunk",), ("sha256:dec",)),
        ),
    )


def test_trace_folds_an_output_back_to_the_source() -> None:
    steps = [edge.step for edge in pack().trace("sha256:vec")]
    assert steps == ["embed", "chunk", "collect"]


def test_trace_does_not_wander_into_unrelated_branches() -> None:
    """계보는 «이 산출물의» 조상만 말해야 한다. 형제까지 딸려 오면 감사에서 못 쓴다."""
    assert "govern" not in [edge.step for edge in pack().trace("sha256:vec")]


def test_trace_of_an_unknown_digest_is_empty_not_wrong() -> None:
    assert pack().trace("sha256:nothing") == ()
