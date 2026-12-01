"""단위 테스트가 함께 쓰는 샘플 run 과 Fake 저장소 · 조회 객체."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from datetime import UTC, datetime

from ardp_packager.bundling.contents import JobRow, RunRow
from ardp_packager.storage import MemoryStorage

T0 = datetime(2026, 10, 13, 1, 0, tzinfo=UTC)


def row(
    run_id: str,
    component_nm: str,
    module_nm: str,
    *,
    status: str = "COMPLETED",
    parents: tuple[str, ...] = (),
    output_uri: str | None = None,
    status_msg: str | None = None,
    attempt_seq: int = 1,
    input_uri: str | None = None,
    version: str | None = "0.1.0",
    doc_id: str | None = None,
) -> RunRow:
    return RunRow(
        run_id=run_id,
        component_nm=component_nm,
        module_nm=module_nm,
        status=status,
        attempt_seq=attempt_seq,
        input_uri=input_uri or f"/upload/{run_id}.pdf",
        output_uri=output_uri,
        component_version=version,
        status_msg=status_msg,
        requested_at=T0,
        completed_at=T0,
        parent_run_ids=tuple(parents),
        doc_id=doc_id,
    )


def chain(
    n: int, *, extract_status: str = "COMPLETED", semantic_status: str = "COMPLETED", job: int = 81
) -> list[RunRow]:
    """문서 하나의 run 3개. 커넥터 → extractor → semantic 순서로 엣지가 있다.

    doc_id 는 오케스트레이터와 같이 커넥터 run_id 이고 세 run 이 같은 값을 갖는다.
    """
    base = f"s3://ardp/job/{job}"
    doc = f"raw-{n}"
    raw = row(doc, "ardp-connector", "main", output_uri=f"{base}/1/raw-{n}/doc{n}.pdf", doc_id=doc)
    ext = row(
        f"ext-{n}",
        "ardp-extractor",
        "main",
        status=extract_status,
        parents=(raw.run_id,),
        output_uri=f"{base}/2/ext-{n}/document.json",
        doc_id=doc,
    )
    sem = row(
        f"sem-{n}",
        "ardp-domain-context-semantic",
        "semantic_analysis",
        status=semantic_status,
        parents=(ext.run_id,),
        output_uri=f"{base}/3/sem-{n}/items.jsonl",
        doc_id=doc,
    )
    return [raw, ext, sem]


class FakeSource:
    def __init__(
        self,
        rows: list[RunRow],
        title: str = "2026 보고서",
        connections: dict[int, tuple[str, dict, str | None]] | None = None,
        requested_at: datetime | None = T0,
        parameters: dict | None = None,
    ) -> None:
        self.rows = rows
        self.title = title
        self.parameters = parameters or {}
        self.connections = connections or {}
        self.requested_at = requested_at

    def job(self, job_id: int) -> JobRow:
        return JobRow(self.title, self.parameters, T0)

    def runs(self, job_id: int) -> Iterator[RunRow]:
        yield from self.rows

    def first_requested_at(self, run_id: str) -> datetime | None:
        return self.requested_at

    def job_connection(self, job_connection_id: int) -> tuple[str, dict, str | None]:
        from ardp_packager.db import ConnectionNotFound

        if job_connection_id not in self.connections:
            raise ConnectionNotFound(f"모르는 job_connection_id: {job_connection_id}")
        return self.connections[job_connection_id]


class FakeFtp:
    """`FtpUploader` Fake. 올린 파일을 메모리에 남기고, 지정하면 실패를 낸다."""

    def __init__(self, fail: Exception | None = None) -> None:
        self.files: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []
        self.target = None
        self.fail = fail

    def __call__(self, target):
        self.target = target
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        pass

    def remove(self, name: str) -> None:
        self.calls.append(("remove", name))
        self.files.pop(name, None)

    def put(self, name: str, stream, size: int) -> None:
        self.calls.append(("put", name))
        if self.fail is not None:
            raise self.fail
        data = stream.read()
        assert len(data) == size
        self.files[name] = data


#: 컴포넌트 → 자기 폴더에 남기는 manifest 이름. 실제 컴포넌트처럼 자기 자신은 해시가 null 이다.
MANIFEST_OF = {
    "ardp-extractor": "extractor_manifest.json",
    "ardp-domain-context-semantic": "semantic_manifest.json",
}


def manifest_for(files: dict[str, bytes], name: str) -> bytes:
    """컴포넌트 manifest 본문. `files` 의 해시 · 크기를 접두사 없는 hex 로 적는다."""
    listed = [
        {"name": n, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)}
        for n, b in files.items()
    ]
    listed.append({"name": name, "sha256": None, "bytes": None})
    return json.dumps({"status": "COMPLETED", "files": listed}).encode()


def store_for(rows: list[RunRow]) -> MemoryStorage:
    """run 마다 output_uri 파일을 놓는다. extractor · semantic 폴더에는 manifest 를 더 놓는다."""
    store = MemoryStorage()
    for r in rows:
        if not r.output_uri:
            continue
        body = f"{r.run_id} 본문".encode()
        store.put(r.output_uri, body)
        name = MANIFEST_OF.get(r.component_nm)
        if name is not None:
            folder, primary = r.output_uri.rsplit("/", 1)
            store.put(f"{folder}/{name}", manifest_for({primary: body}, name))
    return store
