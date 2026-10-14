"""메모리 저장소가 S3 와 같은 규칙으로 동작하는지 확인한다."""

from __future__ import annotations

from ardp_packager.storage import MemoryStorage


def test_memory_storage_lists_only_files_under_the_prefix() -> None:
    store = MemoryStorage()
    store.put("s3://ardp/a/x.json", b"1")
    store.put("s3://ardp/a/sub/y.json", b"22")
    store.put("s3://ardp/b/z.json", b"3")

    found = [(o.name, o.size) for o in store.list("s3://ardp/a/")]

    assert found == [("sub/y.json", 2), ("x.json", 1)]


def test_memory_storage_opens_a_readable_stream() -> None:
    store = MemoryStorage()
    store.put("s3://ardp/a/x.bin", b"abc")

    with store.open("s3://ardp/a/x.bin") as body:
        assert body.read(2) == b"ab"
        assert body.read() == b"c"


def test_memory_multipart_joins_parts_in_order_on_complete() -> None:
    store = MemoryStorage()
    uri = "s3://ardp/t.bin"
    upload_id = store.start_multipart(uri)
    first = store.upload_part(uri, upload_id, 1, b"A")
    second = store.upload_part(uri, upload_id, 2, b"B")

    store.complete_multipart(uri, upload_id, [first, second])

    assert store.objects[uri] == b"AB"
    assert store.open_uploads == 0


def test_memory_abort_leaves_no_object() -> None:
    store = MemoryStorage()
    uri = "s3://ardp/t.bin"
    upload_id = store.start_multipart(uri)
    store.upload_part(uri, upload_id, 1, b"A")

    store.abort_multipart(uri, upload_id)

    assert uri not in store.objects
    assert store.open_uploads == 0
    assert store.aborted == [uri]


def test_memory_storage_aborts_stale_uploads_for_a_key() -> None:
    store = MemoryStorage()
    stale = store.start_multipart("s3://ardp/p.tar.gz")
    other = store.start_multipart("s3://ardp/q.tar.gz")

    store.abort_stale("s3://ardp/p.tar.gz")

    assert store.open_uploads == 1 and store.aborted == ["s3://ardp/p.tar.gz"]
    store.complete_multipart("s3://ardp/q.tar.gz", other, [])
    assert stale  # 사용하지 않는 변수 경고 방지


def test_memory_storage_deletes_an_object() -> None:
    store = MemoryStorage()
    store.put("s3://ardp/a.bin", b"1")

    store.delete("s3://ardp/a.bin")

    assert "s3://ardp/a.bin" not in store.objects


def test_memory_storage_reports_object_size() -> None:
    store = MemoryStorage()
    store.put("s3://ardp/a.bin", b"12345")

    assert store.size("s3://ardp/a.bin") == 5
