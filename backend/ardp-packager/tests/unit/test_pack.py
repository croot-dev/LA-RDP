"""봉인 결과(tar.gz 와 메타 파일 4개)가 설계서 §2 와 같은지 확인한다."""

from __future__ import annotations

import dataclasses
import gzip
import hashlib
import io
import json
import tarfile

import pytest
from ardp_packager.archive import digest_of
from ardp_packager.bundling.workflow import (
    MissingDocId,
    MissingOutput,
    NothingToPack,
    Target,
    UnknownRun,
    callback_status,
    seal,
)
from packager_rows import T0, FakeSource, chain, row, store_for

RUN = "7c1e9a02-0000-4000-8000-000000000000"
TARGET = Target.of(f"s3://ardp/job/81/7/{RUN}/")
#: T0(2026-10-13 01:00 UTC)를 KST 로 적은 이름. 압축 안 최상위 폴더도 같은 이름이다.
ROOT = "81_20261013100000/"
PACK = f"{TARGET.prefix}81_20261013100000.tar.gz"


def _seal(rows, store=None, source=None, **options):
    store = store or store_for(rows)
    sealed = seal(
        TARGET,
        source or FakeSource(rows),
        store,
        version="0.2.0",
        clock=lambda: T0,
        part_size=1024,
        **options,
    )
    return store, sealed


def _members(store, sealed) -> dict[str, bytes | None]:
    """tar 항목 이름 → 본문. 폴더 항목은 None 이다."""
    with tarfile.open(fileobj=io.BytesIO(store.objects[sealed.tar_uri]), mode="r:gz") as tar:
        return {m.name: tar.extractfile(m).read() if m.isfile() else None for m in tar.getmembers()}


def _relation(status: str = "COMPLETED") -> list:
    """Job 당 하나인 관계 분석 run. 부모는 semantic run 이다."""
    rel = row(
        "rel-1",
        "ardp-domain-context-relation",
        "relation_analysis",
        status=status,
        parents=("sem-1",),
        output_uri="s3://ardp/job/81/6/rel-1/relations.jsonl" if status == "COMPLETED" else None,
    )
    return [rel]


def _empty_folder(store, output_uri: str) -> None:
    """run 폴더의 파일을 모두 지운다. manifest 까지 지워야 폴더가 빈다."""
    folder = output_uri.rsplit("/", 1)[0] + "/"
    for uri in [u for u in store.objects if u.startswith(folder)]:
        del store.objects[uri]


def test_tar_holds_the_documents_then_lineage_manifest_checksums() -> None:
    store, sealed = _seal(chain(1) + chain(2, semantic_status="FAILED"))

    assert sealed.tar_uri == PACK
    assert list(_members(store, sealed)) == [
        ROOT + "data/extract/raw-1/extractor_manifest.json",  # manifest 가 폴더에서 먼저 온다
        ROOT + "data/extract/raw-1/document.json",
        ROOT + "data/semantic/raw-1/semantic_manifest.json",
        ROOT + "data/semantic/raw-1/items.jsonl",
        ROOT + "data/relation",
        ROOT + "metadata/lineage.jsonl",
        ROOT + "metadata/job.json",
        ROOT + "metadata/quality.json",
        ROOT + "manifest.json",
        ROOT + "checksums.txt",
    ]


def test_relation_run_folder_goes_whole_under_data_relation() -> None:
    rows = chain(1) + _relation()
    store = store_for(rows)
    store.put("s3://ardp/job/81/6/rel-1/coverage.jsonl", b"{}")
    store, sealed = _seal(rows, store)
    members = _members(store, sealed)
    manifest = json.loads(members[ROOT + "manifest.json"])

    assert [n for n in members if "/relation" in n] == [
        ROOT + "data/relation/coverage.jsonl",
        ROOT + "data/relation/relations.jsonl",
    ]
    assert manifest["components"]["relation"] == {"runs": 1, "files": 2}
    files = {f["path"]: f for f in manifest["files"]}
    rel = files["data/relation/relations.jsonl"]
    assert (rel["run_id"], rel["doc_id"]) == ("rel-1", None)
    lineage = [json.loads(x) for x in members[ROOT + "metadata/lineage.jsonl"].splitlines()]
    assert {x["run_id"]: x["packaged"] for x in lineage}["rel-1"] is True


@pytest.mark.parametrize(
    ("rows", "expected"),
    [([], "not_run"), (_relation("FAILED"), "failed"), (_relation("RUNNING"), "not_run")],
)
def test_without_a_completed_relation_run_the_folder_is_empty(rows, expected) -> None:
    store, sealed = _seal(chain(1) + rows)
    members = _members(store, sealed)
    manifest = json.loads(members[ROOT + "manifest.json"])

    assert members[ROOT + "data/relation"] is None
    assert not any(n.startswith(ROOT + "data/relation/") for n in members)
    assert manifest["components"]["relation"] == expected


def test_include_raw_adds_the_source_files_under_the_doc_id() -> None:
    store, sealed = _seal(chain(1), include_raw=True)

    assert list(_members(store, sealed))[:2] == [
        ROOT + "data/raw/raw-1/doc1.pdf",
        ROOT + "data/extract/raw-1/extractor_manifest.json",
    ]


def test_a_packaged_run_without_doc_id_fails() -> None:
    raw, ext, sem = chain(1)
    rows = [raw, ext, dataclasses.replace(sem, doc_id=None)]

    with pytest.raises(MissingDocId):
        _seal(rows)


def test_checksums_verify_every_file_but_itself() -> None:
    store, sealed = _seal(chain(1))
    members = _members(store, sealed)

    listed = {}
    for line in members[ROOT + "checksums.txt"].decode().splitlines():
        hexdigest, path = line.split("  ", 1)
        listed[path] = hexdigest

    files = {name[len(ROOT) :] for name, body in members.items() if body is not None}
    assert set(listed) == files - {"checksums.txt"}
    for path, hexdigest in listed.items():
        assert hashlib.sha256(members[ROOT + path]).hexdigest() == hexdigest


def test_manifest_fields() -> None:
    store, sealed = _seal(chain(1))
    manifest = json.loads(_members(store, sealed)[ROOT + "manifest.json"])

    assert manifest["dataset_id"] == 81 and manifest["job_id"] == 81
    assert manifest["version"] == RUN and manifest["dataset_name"] == "2026 보고서"
    assert manifest["dependencies"] == []
    assert manifest["components"] == {
        "raw": "not_included",
        "extract": {"runs": 1, "files": 2},
        "semantic": {"runs": 1, "files": 2},
        "relation": "not_run",
        "ground_truth": "not_run",
        "splits": "not_run",
    }
    files = {f["path"]: f for f in manifest["files"]}
    assert "manifest.json" not in files and "checksums.txt" not in files
    assert files["metadata/lineage.jsonl"]["role"] == "lineage"
    semantic = files["data/semantic/raw-1/items.jsonl"]
    assert (semantic["doc_id"], semantic["run_id"]) == ("raw-1", "sem-1")
    assert files["metadata/lineage.jsonl"]["doc_id"] is None
    assert files["metadata/job.json"]["role"] == "job"
    assert files["metadata/quality.json"]["role"] == "quality"


def test_job_json_copies_the_job_row_and_the_seal_time() -> None:
    parameters = {"include_raw": True, "domain_code": "LAW", "job_connection_id": 3}
    rows = chain(1)
    store, sealed = _seal(rows, source=FakeSource(rows, parameters=parameters))

    assert json.loads(_members(store, sealed)[ROOT + "metadata/job.json"]) == {
        "job_id": 81,
        "title": "2026 보고서",
        "parameters": parameters,
        "created_at": "2026-10-13T01:00:00+00:00",
        "completed_at": "2026-10-13T01:00:00+00:00",
    }


def test_manifest_with_raw_counts_and_hashes_the_source_files() -> None:
    store, sealed = _seal(chain(1), include_raw=True)
    manifest = json.loads(_members(store, sealed)[ROOT + "manifest.json"])

    assert manifest["components"]["raw"] == {"runs": 1, "files": 1}
    raw = {f["path"]: f for f in manifest["files"]}["data/raw/raw-1/doc1.pdf"]
    assert (raw["role"], raw["component"], raw["run_id"]) == ("source", "ardp-connector", "raw-1")
    # manifest 는 접두사 없는 hex, 콜백(계보)은 `sha256:` 접두사다
    assert raw["sha256"] == hashlib.sha256("raw-1 본문".encode()).hexdigest()


def test_file_roles_follow_the_callback_outputs() -> None:
    raw, ext, sem = chain(1)
    info = json.dumps({"outputs": [{"name": "document.json", "role": "primary"}]})
    rows = [raw, dataclasses.replace(ext, status_msg=info), sem]
    store, sealed = _seal(rows)
    files = {
        f["path"]: f for f in json.loads(_members(store, sealed)[ROOT + "manifest.json"])["files"]
    }

    assert files["data/extract/raw-1/document.json"]["role"] == "primary"
    assert files["data/extract/raw-1/extractor_manifest.json"]["role"] is None


def test_lineage_lists_every_run_and_marks_what_was_packaged() -> None:
    bundling = row(RUN, "ardp-packager", "bundling", status="RUNNING")
    store, sealed = _seal(chain(1) + chain(2, semantic_status="FAILED") + [bundling])
    lines = [
        json.loads(x) for x in _members(store, sealed)[ROOT + "metadata/lineage.jsonl"].splitlines()
    ]

    assert {x["run_id"]: x["packaged"] for x in lines} == {
        "raw-1": False,  # 기본값은 원본을 넣지 않는다
        "ext-1": True,
        "sem-1": True,
        "raw-2": False,
        "ext-2": False,
        "sem-2": False,
    }


def test_metadata_lives_only_inside_the_tar() -> None:
    """메타 파일은 tar 안에만 있다. run 폴더에 남는 것은 tar.gz 하나다."""
    store, sealed = _seal(chain(1))
    members = _members(store, sealed)

    for name in (
        "manifest.json",
        "checksums.txt",
        "metadata/lineage.jsonl",
        "metadata/job.json",
        "metadata/quality.json",
    ):
        assert ROOT + name in members
    assert [k for k in store.objects if k.startswith(TARGET.prefix)] == [sealed.tar_uri]


def test_callback_status_follows_lineage_info() -> None:
    store, sealed = _seal(chain(1))
    body = json.loads(callback_status(sealed, TARGET))

    primary = body["outputs"][0]
    assert primary["role"] == "primary" and primary["uri"] == sealed.tar_uri
    assert primary["sha256"] == digest_of(store.objects[sealed.tar_uri])
    assert primary["bytes"] == len(store.objects[sealed.tar_uri])
    assert len(body["outputs"]) == 1, "tar.gz 하나만 나간다"
    assert body["inputs"] == [
        {"uri": "s3://ardp/job/81/", "documents": 1, "documents_excluded": 0, "runs": 3}
    ]
    assert [s["name"] for s in body["steps"]] == ["select_documents", "build_bundle"]
    assert body["relation"] == "not_run"


def test_callback_counts_the_documents_left_out() -> None:
    """수집은 됐지만 의미 분석에서 실패한 문서는 `documents_excluded` 로 센다."""
    rows = chain(1) + chain(2, semantic_status="FAILED")
    _, sealed = _seal(rows)

    body = json.loads(callback_status(sealed, TARGET))
    assert body["inputs"][0]["documents"] == 1
    assert body["inputs"][0]["documents_excluded"] == 1


def test_callback_says_whether_relation_was_included() -> None:
    _, sealed = _seal(chain(1) + _relation())

    assert json.loads(callback_status(sealed, TARGET))["relation"] == "included"


def test_nothing_to_pack_starts_no_upload() -> None:
    store = store_for(chain(1, semantic_status="FAILED"))

    with pytest.raises(NothingToPack):
        _seal(chain(1, semantic_status="FAILED"), store)
    assert store.open_uploads == 0 and store.aborted == []


def test_completed_run_with_empty_folder_fails_and_aborts() -> None:
    rows = chain(1)
    store = store_for(rows)
    _empty_folder(store, rows[2].output_uri)  # semantic 폴더를 비운다

    with pytest.raises(MissingOutput):
        _seal(rows, store)
    assert PACK not in store.objects
    assert store.aborted == [PACK]


def test_completed_run_without_output_uri_fails() -> None:
    raw, ext, sem = chain(1)
    rows = [raw, ext, dataclasses.replace(sem, output_uri=None)]

    with pytest.raises(MissingOutput):
        _seal(rows, store_for([raw, ext]))


def test_pack_name_keeps_the_first_attempt_time_across_retries() -> None:
    later = T0.replace(hour=5)  # 재시도는 시각이 늦지만 첫 시도 시각을 쓴다
    rows = chain(1)
    sealed = seal(
        TARGET,
        FakeSource(rows),
        store_for(rows),
        version="0.2.0",
        clock=lambda: later,
        part_size=1024,
    )

    assert sealed.tar_uri == PACK
    assert sealed.root == "81_20261013100000"


def test_unknown_bundling_run_fails_before_upload() -> None:
    rows = chain(1)
    store = store_for(rows)

    with pytest.raises(UnknownRun):
        seal(TARGET, FakeSource(rows, requested_at=None), store, version="0.2.0")
    assert store.open_uploads == 0


def test_target_refuses_an_output_uri_that_is_not_a_run_prefix() -> None:
    with pytest.raises(ValueError):
        Target.of("s3://ardp/job/81/")


def test_a_superseded_seal_stops_and_aborts() -> None:
    from ardp_packager.bundling.workflow import Superseded

    rows = chain(1) + chain(2)
    store = store_for(rows)

    with pytest.raises(Superseded):
        seal(
            TARGET, FakeSource(rows), store, version="0.2.0", part_size=1024, cancelled=lambda: True
        )
    assert PACK not in store.objects
    assert TARGET.prefix + "manifest.json" not in store.objects
    assert store.aborted == [PACK]


def test_stale_uploads_from_a_crashed_seal_are_aborted() -> None:
    rows = chain(1)
    store = store_for(rows)
    store.start_multipart(PACK)  # 재시작 전 봉인이 남긴 업로드

    _seal(rows, store)

    assert store.open_uploads == 0


def test_a_failing_abort_does_not_hide_the_original_error() -> None:
    rows = chain(1)
    store = store_for(rows)
    _empty_folder(store, rows[2].output_uri)

    def broken_abort(uri, upload_id):
        raise OSError("abort 실패")

    store.abort_multipart = broken_abort

    with pytest.raises(MissingOutput):
        _seal(rows, store)


def test_pack_contents_and_callback_are_byte_identical_to_the_recorded_seal() -> None:
    """리팩터링 전 봉인 결과를 고정한다. 값이 바뀌면 팩 형식이 바뀐 것이다.

    gzip 머리에는 압축한 시각이 들어가 압축 바이트와 그 해시는 매번 다르다. 그래서 푼 tar 바이트와,
    팩 해시를 뺀 콜백 본문을 비교한다.
    """
    relation = row(
        "rel-1",
        "ardp-domain-context-relation",
        "relation_analysis",
        parents=("sem-1",),
        output_uri="s3://ardp/job/81/6/rel-1/relations.jsonl",
    )
    rows = chain(1) + chain(2) + chain(3, semantic_status="FAILED") + [relation]
    store, sealed = _seal(rows, include_raw=True)

    tar = gzip.decompress(store.objects[sealed.tar_uri])
    status = json.loads(callback_status(sealed, TARGET))
    status["outputs"][0].pop("sha256")

    assert hashlib.sha256(tar).hexdigest() == (
        "551bf07c9314e7ab940676ad1ed57db64f05a7bfc15c1b3ebae8756a6bc5a46e"
    )
    assert hashlib.sha256(json.dumps(status, sort_keys=True).encode()).hexdigest() == (
        "4a98f51941939851f8b1bfe9dee88ca236742b29be5a13cac9690cee1d11de3a"
    )
