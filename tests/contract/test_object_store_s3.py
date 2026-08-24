"""계약 — `ObjectStorePort` 의 S3 구현이 «실제 저장소»에서 약속을 지키는가.

가짜 저장소로는 검증되지 않는 것들이 있다.

    path-style 주소        virtual-host 기본값이면 «연결은 되는데 버킷을 못 찾는다»
    없는 키의 예외 모양     부르는 쪽이 404 를 그것으로 구분한다
    버킷 자동 생성          첫 쓰기에서 죽으면 설정 문제와 구분되지 않는다
    digest 왕복             바이트가 그대로 돌아오지 않으면 계보가 무너진다

그래서 여기서는 진짜 SeaweedFS 를 쓴다. 떠 있지 않으면 **건너뛴다** — 실패로 두면
인프라 없이 작업하는 사람이 이 파일을 지우게 되고, 그러면 계약이 사라진다.

    make infra-up   으로 띄운다 (S3 API 는 :8333)
"""

from __future__ import annotations

import uuid

import pytest
from ardp.connector.adapters.seaweed import ObjectStoreError, S3ObjectStore


@pytest.fixture(scope="module")
def store() -> S3ObjectStore:
    subject = S3ObjectStore()
    try:
        subject.ensure_bucket()
    except Exception as exc:  # noqa: BLE001 — 어떤 연결 실패든 «없는 것»으로 본다
        pytest.skip(f"오브젝트 스토리지에 닿지 못했다 ({type(exc).__name__}) — make infra-up")
    return subject


@pytest.fixture
def prefix() -> str:
    """테스트끼리 키를 밟지 않게. 같은 버킷을 여러 실행이 공유한다."""
    return f"_contract/{uuid.uuid4().hex[:12]}"


def test_bytes_come_back_exactly(store, prefix) -> None:
    """바이트가 그대로 돌아오지 않으면 digest 가 맞을 리 없다."""
    key = f"{prefix}/roundtrip.bin"
    body = b"\x00\xff ARDP \xed\x95\x9c\xea\xb8\x80 \n\r\n"

    uri = store.put_bytes(key, body)

    assert uri == store.uri_for(key)
    assert store.get_bytes(key) == body
    assert store.get_bytes(key) == body


def test_ensure_bucket_is_idempotent(store) -> None:
    """부팅이 두 번 일어나는 것은 정상이다 — 리로드·재시도·파드 두 개."""
    store.ensure_bucket()
    store.ensure_bucket()


def test_exists_answers_without_reading(store, prefix) -> None:
    key = f"{prefix}/present"
    assert store.exists(key) is False
    store.put_bytes(key, b"x")
    assert store.exists(key) is True


def test_missing_key_is_a_file_not_found(store, prefix) -> None:
    """**404 를 빈 바이트로 돌려주지 않는다.**

    없는 것을 `b""` 로 돌려주면 「아직 안 만들어진 산출물」과 「빈 산출물」이
    같아진다. `ardp-app-api` 의 404 도 그 구분 위에 서 있다.
    """
    with pytest.raises(FileNotFoundError):
        store.get_bytes(f"{prefix}/absent")


def test_uri_and_key_are_inverses(store, prefix) -> None:
    key = f"{prefix}/a/b/c.jsonl"
    assert store.key_for(store.uri_for(key)) == key


def test_a_foreign_bucket_reference_is_refused(store) -> None:
    """다른 버킷의 URI 를 «우리 버킷에서» 찾으면 남의 산출물을 읽고도 성공한다."""
    with pytest.raises(ObjectStoreError):
        store.key_for("s3://someone-elses-bucket/runs/r1/collect/documents.jsonl")
