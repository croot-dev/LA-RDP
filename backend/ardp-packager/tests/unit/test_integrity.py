"""봉인 중 무결성 검사. 이상이 있어도 봉인은 끝나고 결과는 `quality.json` 과 콜백에 남는다."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import tarfile

from ardp_packager.bundling.integrity import FORMAT, from_manifest, from_outputs, hex_of
from ardp_packager.bundling.workflow import Target, callback_status, seal
from packager_rows import T0, FakeSource, chain, manifest_for, row, store_for

RUN = "7c1e9a02-0000-4000-8000-000000000000"
TARGET = Target.of(f"s3://ardp/job/81/7/{RUN}/")
ROOT = "81_20261013100000/"
EXT = "s3://ardp/job/81/2/ext-1/"
SEM = "s3://ardp/job/81/3/sem-1/"


def _seal(rows, store):
    sealed = seal(
        TARGET, FakeSource(rows), store, version="0.2.0", clock=lambda: T0, part_size=1024
    )
    with tarfile.open(fileobj=io.BytesIO(store.objects[sealed.tar_uri]), mode="r:gz") as tar:
        members = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}
    return sealed, members


def _quality(members) -> dict:
    return json.loads(members[ROOT + "metadata/quality.json"])


def _check(members) -> dict:
    return _quality(members)["package_checks"][0]


def test_matching_files_are_verified_and_manifests_are_not_counted() -> None:
    """manifest 는 다른 파일의 기준이라 검사 대상이 아니다. 팩에는 그대로 들어간다."""
    rows = chain(1)
    sealed, members = _seal(rows, store_for(rows))
    quality = _quality(members)
    check = quality["package_checks"][0]

    assert quality["format"] == FORMAT
    assert check["status"] == "passed" and check["issues"] == []
    counts = {"verified": 1, "unchecked": 0, "mismatched": 0, "missing": 0, "unlisted": 0}
    assert check["totals"]["extract"] == counts
    assert check["totals"]["semantic"] == counts
    assert quality["unresolved_checks"] == []
    assert quality["release_decision"] == {}  # 규격이 값을 정하지 않아 자리만 둔다
    assert sealed.integrity == {"status": "passed", **counts, "verified": 2}
    assert ROOT + "data/extract/raw-1/extractor_manifest.json" in members


def test_a_listed_file_without_a_hash_is_unchecked() -> None:
    rows = chain(1)
    store = store_for(rows)
    body = json.dumps({"files": [{"name": "items.jsonl", "sha256": None, "bytes": None}]}).encode()
    store.put(SEM + "semantic_manifest.json", body)

    sealed, members = _seal(rows, store)

    assert _quality(members)["unresolved_checks"] == [
        {"check": "file_integrity", "path": "data/semantic/raw-1/items.jsonl", "reason": "no_hash"}
    ]
    assert sealed.integrity["unchecked"] == 1 and sealed.integrity["status"] == "passed"


def test_a_changed_file_is_packed_and_reported_as_mismatched() -> None:
    rows = chain(1)
    store = store_for(rows)
    store.put(SEM + "items.jsonl", "바뀐 본문".encode())

    sealed, members = _seal(rows, store)
    check = _check(members)

    assert members[ROOT + "data/semantic/raw-1/items.jsonl"] == "바뀐 본문".encode()
    assert check["status"] == "issues_found"
    [issue] = check["issues"]
    assert issue["kind"] == "mismatched" and issue["basis"] == "semantic_manifest.json"
    assert issue["expected"]["sha256"] == hashlib.sha256("sem-1 본문".encode()).hexdigest()
    assert issue["actual"]["sha256"] == hashlib.sha256("바뀐 본문".encode()).hexdigest()
    assert sealed.integrity["mismatched"] == 1


def test_a_listed_file_absent_from_the_folder_is_missing() -> None:
    rows = chain(1)
    store = store_for(rows)
    store.put(
        SEM + "semantic_manifest.json",
        manifest_for(
            {"items.jsonl": "sem-1 본문".encode(), "candidates.json": b"{}"},
            "semantic_manifest.json",
        ),
    )

    _, members = _seal(rows, store)

    assert _check(members)["issues"] == [
        {
            "kind": "missing",
            "path": "data/semantic/raw-1/candidates.json",
            "basis": "semantic_manifest.json",
        }
    ]


def test_an_extra_file_is_packed_and_reported_as_unlisted() -> None:
    rows = chain(1)
    store = store_for(rows)
    store.put(EXT + "old_plan.json", b"{}")

    _, members = _seal(rows, store)

    assert ROOT + "data/extract/raw-1/old_plan.json" in members
    assert _check(members)["issues"] == [
        {"kind": "unlisted", "path": "data/extract/raw-1/old_plan.json"}
    ]


def test_gov_json_is_checked_against_the_policy_snapshot_callback() -> None:
    gov = b'{"policy_version": 3}'
    snapshot = row(
        "gov-1",
        "ardp-governance",
        "policy_snapshot",
        status_msg=json.dumps(
            {
                "outputs": [
                    {
                        "name": "gov.json",
                        "sha256": "sha256:" + hashlib.sha256(gov).hexdigest(),
                        "bytes": len(gov),
                    }
                ]
            }
        ),
    )
    raw, ext, sem = chain(1)
    rows = [raw, ext, dataclasses.replace(sem, parent_run_ids=("ext-1", "gov-1")), snapshot]
    store = store_for(rows)
    store.put(SEM + "gov.json", gov)

    _, members = _seal(rows, store)

    assert _check(members)["issues"] == []
    assert _check(members)["totals"]["semantic"]["verified"] == 2


def test_a_folder_without_its_manifest_reports_it_missing() -> None:
    rows = chain(1)
    store = store_for(rows)
    del store.objects[EXT + "extractor_manifest.json"]

    _, members = _seal(rows, store)
    kinds = [(i["kind"], i["path"]) for i in _check(members)["issues"]]

    assert kinds == [
        ("missing", "data/extract/raw-1/extractor_manifest.json"),
        ("unlisted", "data/extract/raw-1/document.json"),
    ]


def test_an_unreadable_manifest_is_reported() -> None:
    rows = chain(1)
    store = store_for(rows)
    store.put(EXT + "extractor_manifest.json", b"not json")

    _, members = _seal(rows, store)

    assert _check(members)["issues"][0] == {
        "kind": "unreadable_manifest",
        "path": "data/extract/raw-1/extractor_manifest.json",
    }


def test_raw_files_are_checked_against_the_connector_callback() -> None:
    body = "raw-1 본문".encode()
    outputs = [{"name": "doc1.pdf", "sha256": "sha256:" + hashlib.sha256(body).hexdigest()}]
    raw, ext, sem = chain(1)
    rows = [dataclasses.replace(raw, status_msg=json.dumps({"outputs": outputs})), ext, sem]
    store = store_for(rows)
    sealed = seal(
        TARGET, FakeSource(rows), store, version="0.2.0", clock=lambda: T0, include_raw=True
    )

    assert sealed.integrity["status"] == "passed"
    assert sealed.integrity["verified"] == 3


def test_quality_json_refers_to_the_validation_reports_by_hash() -> None:
    rows = chain(1)
    store = store_for(rows)
    report = b'{"status": "valid"}'
    store.put(SEM + "validation_report.json", report)
    store.put(
        SEM + "semantic_manifest.json",
        manifest_for(
            {"items.jsonl": "sem-1 본문".encode(), "validation_report.json": report},
            "semantic_manifest.json",
        ),
    )

    _, members = _seal(rows, store)

    assert _quality(members)["report_refs"] == [
        {
            "path": "data/semantic/raw-1/validation_report.json",
            "sha256": hashlib.sha256(report).hexdigest(),
            "bytes": len(report),
        }
    ]


def test_callback_carries_the_integrity_summary() -> None:
    rows = chain(1)
    store = store_for(rows)
    store.put(EXT + "old_plan.json", b"{}")
    sealed, _ = _seal(rows, store)

    body = json.loads(callback_status(sealed, TARGET))
    assert body["integrity"]["status"] == "issues_found"
    assert body["integrity"]["unlisted"] == 1


def test_hash_notation_is_normalised() -> None:
    assert hex_of("sha256:ABCD") == "abcd"
    assert hex_of("abcd") == "abcd"
    assert hex_of(None) is None


def test_manifest_and_outputs_parsing() -> None:
    assert from_manifest(b"[]", "m.json") is None
    parsed = from_manifest(json.dumps({"files": [{"name": "a", "sha256": "AA"}]}).encode(), "m")
    assert parsed is not None and parsed["a"].sha256 == "aa"
    folders = from_outputs([{"name": "images", "file_count": 3}, {"name": "b"}], "callback")
    assert list(folders) == ["b"]
