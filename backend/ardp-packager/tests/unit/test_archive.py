"""tar.gz 를 스트리밍으로 만들어 조각 업로드하는 동작을 확인한다."""

from __future__ import annotations

import hashlib
import io
import os
import tarfile

import pytest
from ardp_packager.archive import MultipartUpload, SizeMismatch, TarWriter, digest_of
from ardp_packager.storage import MemoryStorage

URI = "s3://ardp/job/81/7/run/pack.tar.gz"


def _untar(blob: bytes) -> list[tuple[str, bytes]]:
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        return [(m.name, tar.extractfile(m).read()) for m in tar.getmembers()]


def test_stream_lands_in_order_with_matching_hashes() -> None:
    store = MemoryStorage()
    upload = MultipartUpload(store, URI, part_size=1024)
    tar = TarWriter(upload, "81_run", mtime=0)
    big = os.urandom(5000)  # 조각(1024바이트) 경계를 여러 번 넘는다

    first = tar.add_stream("data/raw/r1/원본 파일.pdf", len(big), io.BytesIO(big))
    second = tar.add_bytes("manifest.json", b"{}")
    tar.close()
    whole = upload.complete()

    blob = store.objects[URI]
    assert _untar(blob) == [
        ("81_run/data/raw/r1/원본 파일.pdf", big),
        ("81_run/manifest.json", b"{}"),
    ]
    assert first == digest_of(big)
    assert second == "sha256:" + hashlib.sha256(b"{}").hexdigest()
    assert whole == digest_of(blob)
    assert upload.bytes == len(blob)


def test_long_and_korean_names_need_no_pax_header() -> None:
    # pax 를 모르는 tar 는 PaxHeader 를 파일로 풀고 실제 파일 이름을 깨뜨린다
    store = MemoryStorage()
    upload = MultipartUpload(store, URI, part_size=1024)
    tar = TarWriter(upload, "163_" + "f" * 36, mtime=0)
    long_name = f"data/extract/{'b' * 36}/sections/sec-0000.jpg"
    tar.add_bytes(long_name, b"x")
    tar.add_bytes("data/raw/r1/원본 파일.pdf", b"y")
    tar.close()
    upload.complete()

    with tarfile.open(fileobj=io.BytesIO(store.objects[URI]), mode="r:gz") as archive:
        members = archive.getmembers()
    assert all(m.pax_headers == {} for m in members)
    assert [m.name for m in members] == [
        f"163_{'f' * 36}/{long_name}",
        f"163_{'f' * 36}/data/raw/r1/원본 파일.pdf",
    ]


def test_gzip_header_carries_the_inner_tar_name() -> None:
    # 반디집 GUI 는 gzip 머리의 파일 이름이 비어 있으면 큰 팩을 풀지 못한다
    store = MemoryStorage()
    upload = MultipartUpload(store, URI, part_size=1024)
    tar = TarWriter(upload, "81_run", mtime=0)
    tar.add_bytes("manifest.json", b"{}")
    tar.close()
    upload.complete()

    blob = store.objects[URI]
    assert blob[3] & 0x08  # FNAME 플래그
    assert blob[10:].split(b"\0", 1)[0] == b"81_run.tar"


def test_short_stream_is_a_size_mismatch() -> None:
    tar = TarWriter(MultipartUpload(MemoryStorage(), URI, part_size=1024), "r", mtime=0)

    with pytest.raises(SizeMismatch):
        tar.add_stream("a.bin", 10, io.BytesIO(b"123"))


def test_long_stream_is_a_size_mismatch() -> None:
    tar = TarWriter(MultipartUpload(MemoryStorage(), URI, part_size=1024), "r", mtime=0)

    with pytest.raises(SizeMismatch):
        tar.add_stream("a.bin", 3, io.BytesIO(b"123456"))


def test_abort_discards_the_upload() -> None:
    store = MemoryStorage()
    upload = MultipartUpload(store, URI, part_size=1024)
    upload.write(os.urandom(3000))

    upload.abort()

    assert URI not in store.objects
    assert store.open_uploads == 0
    assert store.aborted == [URI]


def test_writes_after_abort_are_discarded() -> None:
    store = MemoryStorage()
    upload = MultipartUpload(store, URI, part_size=1024)
    upload.abort()

    upload.write(os.urandom(5000))  # 정리 중 tarfile 이 남은 바이트를 흘려보내는 경우

    assert store.open_uploads == 0 and URI not in store.objects
