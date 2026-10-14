"""봉인 결과(tar.gz 와 메타 파일 3개)가 설계서 §2 와 같은지 확인한다."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import tarfile

import pytest
from ardp_packager.archive import digest_of
from ardp_packager.pack import MissingOutput, NothingToPack, Target, callback_status, seal
from packager_rows import T0, FakeSource, chain, row, store_for

RUN = "7c1e9a02-0000-4000-8000-000000000000"
TARGET = Target.of(f"s3://ardp/job/81/7/{RUN}/")
ROOT = f"81_{RUN}/"


def _seal(rows, store=None):
    store = store or store_for(rows)
    sealed = seal(
        TARGET, FakeSource(rows), store, version="0.2.0", clock=lambda: T0, part_size=1024
    )
    return store, sealed


def _members(store, sealed) -> dict[str, bytes]:
    with tarfile.open(fileobj=io.BytesIO(store.objects[sealed.tar_uri]), mode="r:gz") as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers()}


def test_tar_holds_the_documents_then_lineage_manifest_checksums() -> None:
    store, sealed = _seal(chain(1) + chain(2, semantic_status="FAILED"))

    assert sealed.tar_uri == f"{TARGET.prefix}81_{RUN}.tar.gz"
    assert list(_members(store, sealed)) == [
        ROOT + "data/raw/raw-1/doc1.pdf",
        ROOT + "data/extract/ext-1/document.json",
        ROOT + "data/extract/ext-1/구성명세.json",
        ROOT + "data/semantic/sem-1/items.jsonl",
        ROOT + "metadata/lineage.jsonl",
        ROOT + "manifest.json",
        ROOT + "checksums.txt",
    ]


def test_checksums_verify_every_file_but_itself() -> None:
    store, sealed = _seal(chain(1))
    members = _members(store, sealed)

    listed = {}
    for line in members[ROOT + "checksums.txt"].decode().splitlines():
        hexdigest, path = line.split("  ", 1)
        listed[path] = hexdigest

    assert set(listed) == {name[len(ROOT) :] for name in members} - {"checksums.txt"}
    for path, hexdigest in listed.items():
        assert hashlib.sha256(members[ROOT + path]).hexdigest() == hexdigest


def test_manifest_fields() -> None:
    store, sealed = _seal(chain(1))
    manifest = json.loads(_members(store, sealed)[ROOT + "manifest.json"])

    assert manifest["dataset_id"] == 81 and manifest["job_id"] == 81
    assert manifest["version"] == RUN and manifest["dataset_name"] == "2026 보고서"
    assert manifest["dependencies"] == []
    assert manifest["components"] == {
        "raw": {"runs": 1, "files": 1},
        "extract": {"runs": 1, "files": 2},
        "semantic": {"runs": 1, "files": 1},
        "relation": "not_included",
        "ground_truth": "not_run",
        "splits": "not_run",
    }
    files = {f["path"]: f for f in manifest["files"]}
    assert "manifest.json" not in files and "checksums.txt" not in files
    assert files["metadata/lineage.jsonl"]["role"] == "lineage"
    raw = files["data/raw/raw-1/doc1.pdf"]
    assert (raw["role"], raw["component"], raw["run_id"]) == ("source", "ardp-connector", "raw-1")
    assert raw["sha256"] == digest_of("raw-1 본문".encode())


def test_file_roles_follow_the_callback_outputs() -> None:
    raw, ext, sem = chain(1)
    info = json.dumps({"outputs": [{"name": "document.json", "role": "primary"}]})
    rows = [raw, dataclasses.replace(ext, status_msg=info), sem]
    store, sealed = _seal(rows)
    files = {
        f["path"]: f for f in json.loads(_members(store, sealed)[ROOT + "manifest.json"])["files"]
    }

    assert files["data/extract/ext-1/document.json"]["role"] == "primary"
    assert files["data/extract/ext-1/구성명세.json"]["role"] is None


def test_lineage_lists_every_run_and_marks_what_was_packaged() -> None:
    bundling = row(RUN, "ardp-packager", "bundling", status="RUNNING")
    store, sealed = _seal(chain(1) + chain(2, semantic_status="FAILED") + [bundling])
    lines = [
        json.loads(x) for x in _members(store, sealed)[ROOT + "metadata/lineage.jsonl"].splitlines()
    ]

    assert {x["run_id"]: x["packaged"] for x in lines} == {
        "raw-1": True,
        "ext-1": True,
        "sem-1": True,
        "raw-2": False,
        "ext-2": False,
        "sem-2": False,
    }


def test_sidecars_match_the_tar_copies() -> None:
    store, sealed = _seal(chain(1))
    members = _members(store, sealed)

    for name in ("manifest.json", "checksums.txt", "metadata/lineage.jsonl"):
        assert store.objects[TARGET.prefix + name] == members[ROOT + name]


def test_callback_status_follows_lineage_info() -> None:
    store, sealed = _seal(chain(1))
    body = json.loads(callback_status(sealed, TARGET))

    primary = body["outputs"][0]
    assert primary["role"] == "primary" and primary["uri"] == sealed.tar_uri
    assert primary["sha256"] == digest_of(store.objects[sealed.tar_uri])
    assert primary["bytes"] == len(store.objects[sealed.tar_uri])
    assert [o["name"] for o in body["outputs"][1:]] == [
        "manifest.json",
        "checksums.txt",
        "metadata/lineage.jsonl",
    ]
    assert body["inputs"] == [{"uri": "s3://ardp/job/81/", "documents": 1, "runs": 3}]
    assert [s["name"] for s in body["steps"]] == ["query", "archive", "seal"]


def test_nothing_to_pack_starts_no_upload() -> None:
    store = store_for(chain(1, semantic_status="FAILED"))

    with pytest.raises(NothingToPack):
        _seal(chain(1, semantic_status="FAILED"), store)
    assert store.open_uploads == 0 and store.aborted == []


def test_completed_run_with_empty_folder_fails_and_aborts() -> None:
    rows = chain(1)
    store = store_for(rows)
    del store.objects[rows[2].output_uri]  # semantic 폴더를 비운다

    with pytest.raises(MissingOutput):
        _seal(rows, store)
    assert f"{TARGET.prefix}81_{RUN}.tar.gz" not in store.objects
    assert store.aborted == [f"{TARGET.prefix}81_{RUN}.tar.gz"]


def test_completed_run_without_output_uri_fails() -> None:
    raw, ext, sem = chain(1)
    rows = [raw, ext, dataclasses.replace(sem, output_uri=None)]

    with pytest.raises(MissingOutput):
        _seal(rows, store_for([raw, ext]))


def test_target_refuses_an_output_uri_that_is_not_a_run_prefix() -> None:
    with pytest.raises(ValueError):
        Target.of("s3://ardp/job/81/")


def test_a_superseded_seal_stops_and_aborts() -> None:
    from ardp_packager.pack import Superseded

    rows = chain(1) + chain(2)
    store = store_for(rows)

    with pytest.raises(Superseded):
        seal(
            TARGET, FakeSource(rows), store, version="0.2.0", part_size=1024, cancelled=lambda: True
        )
    assert f"{TARGET.prefix}81_{RUN}.tar.gz" not in store.objects
    assert TARGET.prefix + "manifest.json" not in store.objects
    assert store.aborted == [f"{TARGET.prefix}81_{RUN}.tar.gz"]


def test_stale_uploads_from_a_crashed_seal_are_aborted() -> None:
    rows = chain(1)
    store = store_for(rows)
    store.start_multipart(f"{TARGET.prefix}81_{RUN}.tar.gz")  # 재시작 전 봉인이 남긴 업로드

    _seal(rows, store)

    assert store.open_uploads == 0


def test_a_failing_abort_does_not_hide_the_original_error() -> None:
    rows = chain(1)
    store = store_for(rows)
    del store.objects[rows[2].output_uri]

    def broken_abort(uri, upload_id):
        raise OSError("abort 실패")

    store.abort_multipart = broken_abort

    with pytest.raises(MissingOutput):
        _seal(rows, store)


def test_a_failed_sidecar_write_removes_the_tarball() -> None:
    rows = chain(1)
    store = store_for(rows)
    original_put = store.put

    def put(uri, data):
        if uri.endswith("checksums.txt"):
            raise OSError("쓰기 실패")
        original_put(uri, data)

    store.put = put

    with pytest.raises(OSError):
        _seal(rows, store)
    assert f"{TARGET.prefix}81_{RUN}.tar.gz" not in store.objects
