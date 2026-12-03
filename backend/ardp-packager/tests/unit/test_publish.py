"""발행 순서와 실패 사유, 기록 내용을 확인한다. FTP 는 Fake 를 쓴다."""

from __future__ import annotations

import hashlib
import json

import pytest
from ardp_packager.publishing.ftp import DeliveryError
from ardp_packager.publishing.workflow import PublishFailed, publish, publish_status
from ardp_packager.storage import MemoryStorage
from packager_rows import T0, FakeFtp, FakeSource

NAME = "81_20261013100000.tar.gz"
PACK = f"s3://ardp/job/81/7/7c1e9a02-0000-4000-8000-000000000000/{NAME}"
OUT = "s3://ardp/job/81/7/bbbbbbbb-0000-4000-8000-000000000000/"
DATA = b"tar.gz bytes"
SECRET = "s3cret-pw"
FTP_CONFIG = {"host": "ftp.example", "port": 21, "base_path": "/in", "username": "u"}


def _setup(connections=None):
    store = MemoryStorage()
    store.put(PACK, DATA)
    source = FakeSource(
        [], connections={12: ("ftp", FTP_CONFIG, SECRET)} if connections is None else connections
    )
    return store, source


def _publish(store, source, ftp, parameters=None):
    return publish(
        PACK,
        OUT,
        {"job_connection_id": 12} if parameters is None else parameters,
        source,
        store,
        clock=lambda: T0,
        connect=ftp,
    )


def test_pack_and_hash_file_are_delivered() -> None:
    store, source = _setup()
    ftp = FakeFtp()

    published = _publish(store, source, ftp)

    digest = hashlib.sha256(DATA).hexdigest()
    assert ftp.files == {NAME: DATA, f"{NAME}.sha256": f"{digest}  {NAME}\n".encode()}
    assert list(ftp.files) == [NAME, f"{NAME}.sha256"], "tar.gz 를 먼저 올려야 한다"
    assert ftp.target.base_path == "/in"
    assert published.record == {
        "pack_uri": PACK,
        "destination": f"ftp://ftp.example:21/in/{NAME}",
        "job_connection_id": 12,
        "bytes": len(DATA),
        "sha256": f"sha256:{digest}",
        "delivered_at": T0.isoformat(timespec="seconds"),
    }
    assert store.objects[OUT + "published.json"] == published.record_bytes


def test_callback_status_follows_lineage_info() -> None:
    store, source = _setup()
    published = _publish(store, source, FakeFtp())

    body = json.loads(publish_status(published))

    assert body["outputs"][0]["uri"] == OUT + "published.json"
    assert body["outputs"][0]["role"] == "primary"
    assert body["inputs"] == [
        {"uri": PACK, "bytes": len(DATA), "sha256": published.record["sha256"]}
    ]
    assert [s["name"] for s in body["steps"]] == ["connect_destination", "upload_bundle"]
    assert {s["tool"] for s in body["steps"]} == {"ardp-packager/unknown"}
    assert body["destination"]["type"] == "ftp"
    assert body["destination"]["path"].endswith("/" + PACK.rsplit("/", 1)[-1])
    assert "password" not in json.dumps(body["destination"])


def test_input_that_is_not_a_pack_is_refused() -> None:
    store, source = _setup()

    with pytest.raises(PublishFailed, match="입력 팩 없음"):
        publish(
            OUT + "manifest.json", OUT, {"job_connection_id": 12}, source, store, connect=FakeFtp()
        )


def test_missing_pack_object_is_refused() -> None:
    store, source = _setup()
    del store.objects[PACK]

    with pytest.raises(PublishFailed, match="입력 팩 없음"):
        _publish(store, source, FakeFtp())


@pytest.mark.parametrize(
    "parameters",
    [{}, {"job_connection_id": None}, {"job_connection_id": True}, {"job_connection_id": "12"}],
)
def test_missing_or_invalid_job_connection_id(parameters) -> None:
    store, source = _setup()

    with pytest.raises(PublishFailed, match="목적지 접속 정보 없음"):
        _publish(store, source, FakeFtp(), parameters)


def test_unknown_job_connection_is_refused() -> None:
    store, source = _setup(connections={})

    with pytest.raises(PublishFailed, match="목적지 접속 정보 없음"):
        _publish(store, source, FakeFtp())


def test_non_ftp_destination_is_refused() -> None:
    store, source = _setup(connections={12: ("postgres", {}, None)})

    with pytest.raises(PublishFailed, match="지원하지 않는 목적지"):
        _publish(store, source, FakeFtp())


def test_delivery_error_becomes_the_reason_and_nothing_is_recorded() -> None:
    store, source = _setup()

    with pytest.raises(PublishFailed, match="목적지 인증 실패"):
        _publish(
            store, source, FakeFtp(fail=DeliveryError("목적지 인증 실패: ftp://ftp.example:21/in"))
        )
    assert OUT + "published.json" not in store.objects


def test_secret_never_leaves_the_packager() -> None:
    store, source = _setup()
    published = _publish(store, source, FakeFtp())

    assert SECRET not in published.record_bytes.decode()
    assert SECRET not in publish_status(published)


def test_old_hash_file_is_removed_before_the_pack_is_replaced() -> None:
    store, source = _setup()
    ftp = FakeFtp()

    _publish(store, source, ftp)

    assert ftp.calls[:2] == [("remove", f"{NAME}.sha256"), ("put", NAME)]


def test_published_json_is_written_only_after_the_hash_file() -> None:
    """목적지의 `.sha256` 은 전송 완료 신호다. `published.json` 은 그 신호까지 보낸 뒤에 쓴다."""
    store, source = _setup()
    events: list[tuple[str, str]] = []
    ftp = FakeFtp()
    ftp.calls = events
    put = store.put

    def record_put(uri, data):
        events.append(("store", uri.rsplit("/", 1)[1]))
        put(uri, data)

    store.put = record_put

    _publish(store, source, ftp)

    assert events == [
        ("remove", f"{NAME}.sha256"),
        ("put", NAME),
        ("put", f"{NAME}.sha256"),
        ("store", "published.json"),
    ]
