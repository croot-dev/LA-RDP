"""S3 오브젝트 스토어 — **포트 적합성 스위트를 «다른 구현»으로 다시 돌린다.**

포트를 두는 이유는 교체 가능성이다. 그 주장은 「같은 검사가 두 구현에서 통과한다」로만
증명된다. 여기서는 `filesystem` 과 같은 불변식을 `s3` 구현에 건다.

실제 대상은 SeaweedFS(개발) 또는 AWS S3(고객)지만, 검사에 필요한 것은 «S3 API 를
말하는 무엇»이다. moto 로 그 API 를 세워 두고 같은 것을 묻는다 — 컨테이너 없이 돈다.
"""

from __future__ import annotations

import pytest

boto3 = pytest.importorskip("boto3")
moto = pytest.importorskip("moto")

from ardp.core.contract import digest_of  # noqa: E402
from ardp.core.pipeline.artifacts import ArtifactStore  # noqa: E402


@pytest.fixture
def store():
    from ardp.store.object.s3 import autoconfigure

    with moto.mock_aws():
        yield autoconfigure({"bucket": "ardp", "region": "us-east-1"})


def test_bucket_is_created_on_first_use(store) -> None:
    """«버킷을 먼저 만드세요»가 첫 실행의 마찰이 되면 안 된다."""
    assert store.put_bytes("first/key.json", b"{}").startswith("s3://ardp/")


def test_round_trips_and_inverts_uris(store) -> None:
    """`key_for(uri_for(k)) == k` 가 깨지면 ArtifactRef 가 자기 데이터를 못 찾는다."""
    key, body = "runs/run-1/_/collect/documents.jsonl", "본문\n".encode()
    uri = store.put_bytes(key, body)

    assert uri == "s3://ardp/" + key
    assert store.get_bytes(key) == body
    assert store.key_for(uri) == key
    assert store.uri_for(key) == uri


def test_uri_does_not_hardcode_the_endpoint(store) -> None:
    """**엔드포인트가 URI 에 박히면 스토리지를 옮길 때 과거 계보가 끊긴다.**"""
    uri = store.put_bytes("k", b"x")
    assert uri.startswith("s3://")
    assert "localhost" not in uri and "http" not in uri


def test_reports_absence_rather_than_guessing(store) -> None:
    assert not store.exists("definitely/absent")
    with pytest.raises(FileNotFoundError):
        store.get_bytes("definitely/absent")


def test_refuses_a_reference_from_another_bucket(store) -> None:
    """다른 버킷의 참조를 조용히 읽으면 «어느 실행의 산출물인가»가 흐려진다."""
    with pytest.raises(ValueError, match="다른 버킷"):
        store.key_for("s3://other-bucket/runs/x.jsonl")


def test_artifact_store_works_unchanged_on_top_of_it(store) -> None:
    """파이프라인 쪽 코드가 «한 줄도» 달라지지 않는다는 것이 포트의 요점이다."""
    artifacts = ArtifactStore(store)
    ref = artifacts.write(
        run_id="run-1",
        partition="2026-08-01|handbook",
        step="collect",
        kind="documents",
        records=[{"source_id": "a.md", "text": "본문"}],
    )
    assert ref.digest == digest_of(artifacts.read_raw(ref))
    assert artifacts.read(ref)[0]["source_id"] == "a.md"
