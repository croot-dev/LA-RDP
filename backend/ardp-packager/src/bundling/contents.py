"""봉인 대상을 고른다. run을 분류하고 문서 사슬과 `lineage.jsonl` 한 줄을 만든다.

DB나 S3에 접근하지 않는다. 선택 규칙의 배경은
`docs/superpowers/specs/2026-10-13-packager-bundling-design.md`에 있다.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

COMPLETED = "COMPLETED"
FAILED = "FAILED"
RAW, EXTRACT, SEMANTIC, RELATION = "raw", "extract", "semantic", "relation"

#: `(component_nm, module_nm)` → 팩 안 폴더. 여기 없는 run은 lineage 에만 기록한다.
FOLDERS: dict[tuple[str, str], str] = {
    ("ardp-connector", "main"): RAW,
    ("ardp-extractor", "main"): EXTRACT,
    ("ardp-domain-context-semantic", "semantic_analysis"): SEMANTIC,
    ("ardp-domain-context-relation", "relation_analysis"): RELATION,
}
#: 단계 폴더 → 컴포넌트가 남기는 manifest 이름. 무결성 검사는 이 파일의 `files[]`와 대조한다.
MANIFESTS: dict[str, str] = {
    EXTRACT: "extractor_manifest.json",
    SEMANTIC: "semantic_manifest.json",
    RELATION: "relation_manifest.json",
}
_OUTPUT_KEYS = ("name", "sha256", "bytes", "file_count")


@dataclass(frozen=True)
class JobRow:
    """오케스트레이터 Job 하나. `db.Database.job`이 만든다."""

    title: str
    #: 사용자가 고른 실행 옵션. 해석하지 않고 `metadata/job.json`에 그대로 옮긴다.
    parameters: dict[str, Any]
    created_at: datetime


@dataclass(frozen=True)
class RunRow:
    """오케스트레이터 run 하나의 최신 시도. `db.Database.runs`가 한 줄씩 만든다."""

    run_id: str
    component_nm: str
    module_nm: str
    status: str
    attempt_seq: int
    input_uri: str
    output_uri: str | None
    component_version: str | None
    status_msg: str | None
    requested_at: datetime | None
    completed_at: datetime | None
    parent_run_ids: tuple[str, ...]
    #: 문서의 신원. 오케스트레이터 `orc_run.doc_id`(017)로 수집 run_id 다. n-file run은 None.
    doc_id: str | None = None


def lineage_info(status_msg: str | None) -> dict[str, Any] | None:
    """콜백 `status_msg`가 JSON 객체일 때만 푼다.

    오케스트레이터 `_lineage_info`와 같은 규칙이다.
    """
    if not status_msg:
        return None
    try:
        value = json.loads(status_msg)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


@dataclass(frozen=True, eq=False)
class Indexed:
    """선택에 필요한 값만 남긴 run. 수만 건을 메모리에 둘 수 있게 작게 유지한다."""

    run_id: str
    component: str
    folder: str | None
    status: str
    output_uri: str | None
    parents: tuple[str, ...]
    doc_id: str | None = None
    roles: dict[str, str | None] = field(default_factory=dict)
    #: 콜백 `status_msg.outputs`의 이름 · 해시 · 크기. manifest가 없는 run 만 남긴다.
    outputs: tuple[dict[str, Any], ...] = ()


def index_entry(run: RunRow) -> Indexed:
    info = lineage_info(run.status_msg) or {}
    listed = info.get("outputs")
    items = [o for o in (listed if isinstance(listed, list) else []) if isinstance(o, dict)]
    roles = {o["name"]: o.get("role") for o in items if isinstance(o.get("name"), str)}
    folder = FOLDERS.get((run.component_nm, run.module_nm))
    # 수만 건을 메모리에 두므로 manifest로 대조하는 run은 콜백 목록을 남기지 않는다
    outputs = (
        ()
        if folder in MANIFESTS
        else tuple({k: o[k] for k in _OUTPUT_KEYS if k in o} for o in items)
    )
    return Indexed(
        run_id=run.run_id,
        component=run.component_nm,
        folder=folder,
        status=run.status,
        output_uri=run.output_uri,
        parents=run.parent_run_ids,
        doc_id=run.doc_id,
        roles=roles,
        outputs=outputs,
    )


@dataclass(frozen=True, eq=False)
class Document:
    """팩에 넣을 문서 하나. 세 run이 모두 `COMPLETED` 다."""

    raw: Indexed
    extract: Indexed
    semantic: Indexed

    @property
    def runs(self) -> tuple[Indexed, Indexed, Indexed]:
        return (self.raw, self.extract, self.semantic)


def select_documents(entries: Iterable[Indexed]) -> list[Document]:
    """커넥터 → extractor → semantic이 모두 성공한 문서를 루트 run_id 순으로 돌려준다."""
    by_id = {e.run_id: e for e in entries}
    children: dict[str, list[Indexed]] = {}
    for entry in by_id.values():
        for parent in entry.parents:
            children.setdefault(parent, []).append(entry)

    def completed_child(parent: Indexed, folder: str) -> Indexed | None:
        found = sorted(
            (
                c
                for c in children.get(parent.run_id, [])
                if c.folder == folder and c.status == COMPLETED
            ),
            key=lambda c: c.run_id,
        )
        return found[0] if found else None

    documents: list[Document] = []
    roots = sorted(
        (e for e in by_id.values() if e.folder == RAW and e.status == COMPLETED),
        key=lambda e: e.run_id,
    )
    for raw in roots:
        extract = completed_child(raw, EXTRACT)
        semantic = completed_child(extract, SEMANTIC) if extract else None
        if extract and semantic:
            documents.append(Document(raw, extract, semantic))
    return documents


def lineage_record(run: RunRow, job_id: int) -> dict[str, Any]:
    """`metadata/lineage.jsonl` 한 줄. `packaged`는 선택이 끝난 뒤 `workflow.seal`이 채운다."""
    info = lineage_info(run.status_msg) or {}

    def listed(key: str, fallback: list[Any]) -> list[Any]:
        value = info.get(key)
        return value if isinstance(value, list) else fallback

    return {
        "run_id": run.run_id,
        "job_id": job_id,
        "doc_id": run.doc_id,
        "component": run.component_nm,
        "module": run.module_nm,
        "status": run.status,
        "attempt": run.attempt_seq,
        "version": run.component_version,
        "input_refs": listed("inputs", [{"uri": run.input_uri}]),
        "output_refs": listed("outputs", [{"uri": run.output_uri}] if run.output_uri else []),
        "method_refs": listed("steps", []),
        "depends_on_run_ids": list(run.parent_run_ids),
        "started_at": _iso(run.requested_at),
        "ended_at": _iso(run.completed_at),
        "error": run.status_msg if run.status == FAILED else None,
        "stub": info.get("stub") is True,
    }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="seconds") if value else None


__all__ = [
    "COMPLETED",
    "EXTRACT",
    "FOLDERS",
    "MANIFESTS",
    "RAW",
    "RELATION",
    "SEMANTIC",
    "Document",
    "Indexed",
    "RunRow",
    "index_entry",
    "lineage_info",
    "lineage_record",
    "select_documents",
]
