"""run 분류 · 문서 선택 · lineage 한 줄을 확인한다."""

from __future__ import annotations

import json

from ardp_packager.bundling.contents import index_entry, lineage_record, select_documents
from packager_rows import T0, chain, row


def _docs(rows):
    return select_documents(index_entry(r) for r in rows)


def test_a_document_needs_all_three_runs_completed() -> None:
    rows = chain(1) + chain(2, extract_status="FAILED") + chain(3, semantic_status="FAILED")

    assert [d.raw.run_id for d in _docs(rows)] == ["raw-1"]


def test_relation_failure_does_not_drop_a_document() -> None:
    relation = row(
        "rel-1",
        "ardp-domain-context-relation",
        "relation_analysis",
        status="FAILED",
        parents=("sem-1",),
    )

    docs = _docs(chain(1) + [relation])

    assert [(d.raw.run_id, d.extract.run_id, d.semantic.run_id) for d in docs] == [
        ("raw-1", "ext-1", "sem-1")
    ]


def test_runs_outside_the_pack_folders_are_not_classified() -> None:
    assert index_entry(row("bnd", "ardp-packager", "bundling")).folder is None
    assert (
        index_entry(row("rel", "ardp-domain-context-relation", "relation_analysis")).folder
        == "relation"
    )


def test_a_raw_run_without_children_is_not_a_document() -> None:
    alone = row("raw-9", "ardp-connector", "main", output_uri="s3://ardp/job/81/1/raw-9/a.pdf")

    assert _docs([alone]) == []


def test_roles_come_from_the_callback_outputs() -> None:
    info = json.dumps(
        {"outputs": [{"name": "document.json", "role": "primary"}, {"name": "blocks.jsonl"}]}
    )

    entry = index_entry(row("ext-1", "ardp-extractor", "main", status_msg=info))

    assert entry.roles == {"document.json": "primary", "blocks.jsonl": None}


def test_non_json_status_msg_is_ignored() -> None:
    for msg in ("추출 실패", "[1, 2]", ""):
        entry = index_entry(row("ext-1", "ardp-extractor", "main", status_msg=msg))
        record = lineage_record(row("ext-1", "ardp-extractor", "main", status_msg=msg), 81)

        assert entry.roles == {}
        assert record["method_refs"] == []
        assert record["input_refs"] == [{"uri": "/upload/ext-1.pdf"}]


def test_lineage_record_fields() -> None:
    info = json.dumps(
        {
            "inputs": [{"uri": "s3://in/a.pdf"}],
            "outputs": [{"uri": "s3://out/document.json", "name": "document.json"}],
            "steps": [{"name": "parse", "tool": "x"}],
            "stub": True,
        }
    )
    run = row(
        "ext-1",
        "ardp-extractor",
        "main",
        parents=("raw-1",),
        status_msg=info,
        output_uri="s3://out/document.json",
        doc_id="raw-1",
    )

    assert lineage_record(run, 81) == {
        "run_id": "ext-1",
        "job_id": 81,
        "doc_id": "raw-1",
        "component": "ardp-extractor",
        "module": "main",
        "status": "COMPLETED",
        "attempt": 1,
        "version": "0.1.0",
        "input_refs": [{"uri": "s3://in/a.pdf"}],
        "output_refs": [{"uri": "s3://out/document.json", "name": "document.json"}],
        "method_refs": [{"name": "parse", "tool": "x"}],
        "depends_on_run_ids": ["raw-1"],
        "started_at": T0.isoformat(timespec="seconds"),
        "ended_at": T0.isoformat(timespec="seconds"),
        "error": None,
        "stub": True,
    }


def test_failed_run_keeps_its_error_and_falls_back_to_uris() -> None:
    run = row(
        "raw-2",
        "ardp-connector",
        "main",
        status="FAILED",
        status_msg="원천 접속 실패",
        input_uri="/upload/b.pdf",
    )

    record = lineage_record(run, 81)

    assert record["error"] == "원천 접속 실패"
    assert record["input_refs"] == [{"uri": "/upload/b.pdf"}]
    assert record["output_refs"] == []
    assert record["stub"] is False


def test_an_n_file_run_has_no_doc_id() -> None:
    run = row("rel-1", "ardp-domain-context-relation", "relation_analysis")

    assert lineage_record(run, 81)["doc_id"] is None
