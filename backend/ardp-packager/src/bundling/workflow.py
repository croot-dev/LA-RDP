"""대상 run을 골라 산출물과 메타 파일 5개를 tar.gz 하나로 봉인한다.

`seal()`은 다음 순서로 봉인한다.

    1. 조회     Job의 run을 한 번 훑어 색인을 만들고 계보 줄을 임시 파일에 쓴다
    2. 선택     `select_documents()`로 문서를 선택하고 `_relation()`으로 관계 분석 run을 선택한다
    3. 스트리밍  S3에서 읽은 파일을 tar.gz로 압축해 멀티파트 업로드로 바로 올린다 (`archive`)
                 읽으며 계산한 해시를 컴포넌트가 기록한 값과 대조한다 (`integrity`)
    4. 메타     `_add_metadata()`가 lineage, job, quality, manifest, checksums 순서로 tar에 기록한다
    5. 완료     업로드를 완료한다. 중간에 실패하거나 중단되면 업로드를 취소한다
"""

from __future__ import annotations

import io
import json
import logging
import tempfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import IO, Any, Protocol

from ..archive import PART_SIZE, MultipartUpload, SizeMismatch, TarWriter
from ..db import JobNotFound
from ..storage import Storage
from .contents import (
    COMPLETED,
    FAILED,
    MANIFESTS,
    RAW,
    RELATION,
    Document,
    Indexed,
    JobRow,
    RunRow,
    index_entry,
    lineage_record,
    select_documents,
)
from .integrity import Checker, Expected, from_manifest, from_outputs, hex_of
from .metadata import build_job, build_manifest, checksums_text, file_entry
from .target import Target

_PACKAGER = "ardp-packager"
log = logging.getLogger(_PACKAGER)


class Source(Protocol):
    """봉인 대상 run을 조회하는 인터페이스다.

    운영 환경에서는 DB에서, 테스트와 데모에서는 메모리에서 조회한다.
    """

    def job(self, job_id: int) -> JobRow: ...
    def runs(self, job_id: int) -> Iterator[RunRow]: ...
    def first_requested_at(self, run_id: str) -> datetime | None: ...


class NothingToPack(RuntimeError):
    """semantic까지 성공한 문서가 없다."""


class Superseded(RuntimeError):
    """같은 run의 새 시도가 들어와 이 봉인을 중단한다. 콜백은 새 시도가 보낸다."""


class MissingOutput(RuntimeError):
    """성공한 run 인데 산출물 위치가 없거나 그 폴더가 비어 있다."""


class UnknownRun(RuntimeError):
    """봉인 run의 요청 시각을 찾을 수 없다. 팩 이름을 정할 수 없다."""


class MissingDocId(RuntimeError):
    """팩에 넣을 run에 `doc_id`가 없다. 폴더 이름을 정할 수 없다."""


#: 봉인 실패 콜백의 `error_code`. 여기 없는 예외는 `seal_failed` 다.
_ERROR_CODES: dict[type[Exception], str] = {
    NothingToPack: "nothing_to_pack",
    MissingOutput: "missing_output",
    MissingDocId: "missing_doc_id",
    UnknownRun: "unknown_run",
    SizeMismatch: "size_mismatch",
    JobNotFound: "job_not_found",
}


def error_code_of(exc: Exception) -> str:
    """봉인 중 난 예외를 실패 콜백의 `error_code`로 바꾼다. 하위 클래스는 묶지 않는다."""
    return _ERROR_CODES.get(type(exc), "seal_failed")


@dataclass(frozen=True)
class Sealed:
    """성공 콜백의 `status_msg`를 구성하는 봉인 결과."""

    tar_uri: str
    #: tar 안 최상위 폴더. 팩 파일 이름에서 확장자를 뺀 것과 같다.
    root: str
    outputs: list[dict[str, Any]]
    documents: int
    runs: int
    steps: list[dict[str, Any]]
    #: 수집은 됐지만 팩에 들어가지 못한 문서 수다. 뒤 단계가 실패했거나 정지된 문서다.
    documents_excluded: int = 0
    #: 관계 분석을 넣었는가. `included` · `failed` · `not_run` 중 하나다.
    relation: str = "not_run"
    #: 무결성 검사 건수 요약. 상세는 팩 안 `metadata/quality.json`에 있다.
    integrity: dict[str, Any] = field(default_factory=dict)


def _now() -> datetime:
    return datetime.now(UTC)


def seal(
    target: Target,
    source: Source,
    storage: Storage,
    *,
    version: str,
    clock: Callable[[], datetime] = _now,
    part_size: int = PART_SIZE,
    cancelled: Callable[[], bool] = lambda: False,
    include_raw: bool = False,
) -> Sealed:
    """Job의 run을 조회해 고른 문서의 파일을 `{target.prefix}{팩 이름}.tar.gz`로 봉인한다.

    팩 이름은 봉인 run의 첫 요청 시각으로 정한다. 재시도해도 같은 키에 덮어쓴다.
    `include_raw`가 거짓이면 수집 원본(`data/raw`)은 넣지 않는다. 문서 선택 규칙은 같다.
    관계 분석은 Job 당 run 하나라 성공한 run의 폴더를 `data/relation/`에 통째로 넣는다.
    성공한 run이 없으면 빈 `data/relation/`을 두고 manifest에 상태를 적는다.
    `cancelled`는 파일마다, 그리고 업로드 완료 직전에 확인한다.

    Raises:
        NothingToPack: 포함할 문서가 0건이다. 업로드를 시작하지 않는다.
        MissingOutput: 포함할 run의 산출물이 없다. 업로드는 취소된다.
        MissingDocId: 포함할 run에 `doc_id`가 없다. 업로드는 취소된다.
        UnknownRun: 봉인 run의 요청 시각이 없다. 업로드를 시작하지 않는다.
        SizeMismatch: S3 목록과 실제 읽은 크기가 다르다. 업로드는 취소된다.
        Superseded: `cancelled()`가 참이 되었다. 업로드는 취소되고 메타 파일은 쓰지 않는다.
    """
    tool = f"{_PACKAGER}/{version}"
    query_started = clock()
    # 재시도해도 이름이 같도록 첫 시도의 요청 시각을 쓴다
    requested_at = source.first_requested_at(target.run_id)
    if requested_at is None:
        raise UnknownRun(f"{target.run_id}: 봉인 run 의 요청 시각이 없다")
    name = target.pack_name(requested_at)
    job = source.job(target.job_id)
    with tempfile.TemporaryFile() as pending_lineage, tempfile.TemporaryFile() as lineage:
        # 1. 조회 · 2. 선택
        indexed_runs = _index_runs(source, target, pending_lineage)
        steps = [_step("select_documents", tool, query_started, clock())]
        documents = select_documents(indexed_runs)
        if not documents:
            raise NothingToPack("봉인 대상 문서 없음")
        runs_to_archive, relation_status = _runs_to_archive(documents, indexed_runs, include_raw)
        selected_run_ids = {run.run_id for run in runs_to_archive}
        lineage_size = _mark_packaged(pending_lineage, lineage, selected_run_ids)

        # 3. 스트리밍 · 4. 메타 · 5. 완료 — 업로드가 열려 있는 구간
        archive_started = clock()
        tar_uri = f"{target.prefix}{name}.tar.gz"
        # 재시작 전 봉인이 남긴 미완료 업로드를 먼저 정리한다
        storage.abort_stale(tar_uri)
        upload = MultipartUpload(storage, tar_uri, part_size=part_size)
        checker = Checker()
        try:
            tar = TarWriter(upload, name, mtime=archive_started.timestamp())
            runs_by_id = {entry.run_id: entry for entry in indexed_runs}
            files = _add_run_files(tar, storage, runs_to_archive, cancelled, checker, runs_by_id)
            if relation_status is not None:
                tar.add_dir(f"data/{RELATION}")
            _add_metadata(
                tar,
                files,
                target=target,
                job=job,
                lineage=lineage,
                lineage_size=lineage_size,
                checker=checker,
                created_at=archive_started,
                clock=clock,
                include_raw=include_raw,
                relation_status=relation_status,
            )
            tar.close()
            # tar를 다 쓴 뒤에도 한 번 더 본다. 완료한 뒤에는 새 시도와 같은 키를 덮어쓰게 된다
            _raise_if_cancelled(cancelled)
            tar_sha = upload.complete()
        except BaseException:
            _abort_upload(upload)
            raise
        steps.append(_step("build_bundle", tool, archive_started, clock()))

    # 메타 파일은 tar 안에만 둔다. S3에 같은 내용의 사본을 따로 올리지 않는다.
    outputs = [_output(tar_uri, f"{name}.tar.gz", upload.bytes, tar_sha, "primary")]
    collected_run_count = len({entry.run_id for entry in indexed_runs if entry.folder == RAW})
    return Sealed(
        tar_uri,
        name,
        outputs,
        len(documents),
        len(indexed_runs),
        steps,
        documents_excluded=collected_run_count - len(documents),
        relation="included" if relation_status is None else relation_status,
        integrity=checker.summary(),
    )


def callback_status(sealed: Sealed, target: Target) -> str:
    """콜백 `status_msg` (LINEAGE_INFO). `inputs`는 목록 대신 요약만 포함한다."""
    return json.dumps(
        {
            "outputs": sealed.outputs,
            "inputs": [
                {
                    "uri": target.job_prefix,
                    "documents": sealed.documents,
                    "documents_excluded": sealed.documents_excluded,
                    "runs": sealed.runs,
                }
            ],
            "steps": sealed.steps,
            "relation": sealed.relation,
            "integrity": sealed.integrity,
        },
        ensure_ascii=False,
    )


def prefix_of(output_uri: str | None) -> str | None:
    """run의 S3 폴더. 콜백 `output_uri`는 대표 파일 하나라 그 파일의 폴더를 쓴다."""
    if not output_uri or not output_uri.startswith("s3://"):
        return None
    return output_uri if output_uri.endswith("/") else output_uri.rsplit("/", 1)[0] + "/"


def _index_runs(source: Source, target: Target, pending_lineage: IO[bytes]) -> list[Indexed]:
    """Job의 run을 한 번 훑어 선택용 색인을 만들고, run 마다 계보 한 줄을 임시 파일에 쓴다.

    run이 수만 건일 수 있어 계보 줄은 메모리에 두지 않는다. `packaged`는 선택 뒤에 채운다.
    """
    indexed_runs = []
    for run in source.runs(target.job_id):
        if run.run_id == target.run_id:
            continue  # 봉인 중인 자기 run은 기록하지 않는다
        indexed_runs.append(index_entry(run))
        pending_lineage.write(_line(lineage_record(run, target.job_id)))
    return indexed_runs


def _runs_to_archive(
    documents: list[Document], indexed_runs: list[Indexed], include_raw: bool
) -> tuple[list[Indexed], str | None]:
    """팩에 넣을 run과 관계 분석의 manifest 상태. 관계 분석을 넣으면 상태는 None 이다."""
    runs_to_archive = [
        run for document in documents for run in document.runs if include_raw or run.folder != RAW
    ]
    relation, relation_status = _relation(indexed_runs)
    if relation is not None:
        runs_to_archive.append(relation)
    return runs_to_archive, relation_status


def _raise_if_cancelled(cancelled: Callable[[], bool]) -> None:
    if cancelled():
        raise Superseded("같은 run 의 새 시도가 들어와 봉인을 중단했다")


def _abort_upload(upload: MultipartUpload) -> None:
    """실패한 봉인의 업로드를 취소한다. 취소마저 실패해도 원래 예외를 가리지 않는다."""
    try:
        upload.abort()
    except Exception:  # noqa: BLE001  원래 실패 원인을 가리지 않는다
        log.exception("업로드 취소 실패 %s", upload.uri)


def _relation(entries: list[Indexed]) -> tuple[Indexed | None, str | None]:
    """넣을 관계 분석 run과 manifest 상태. 성공한 run이 있으면 `(run, None)` 이다."""
    runs = sorted((e for e in entries if e.folder == RELATION), key=lambda e: e.run_id)
    completed = [e for e in runs if e.status == COMPLETED]
    if completed:
        return completed[0], None
    return None, "failed" if any(e.status == FAILED for e in runs) else "not_run"


def _add_run_files(
    tar: TarWriter,
    storage: Storage,
    runs: list[Indexed],
    cancelled: Callable[[], bool],
    checker: Checker,
    runs_by_id: Mapping[str, Indexed],
) -> list[dict[str, Any]]:
    """run 폴더의 파일을 `data/{단계}/{doc_id}/` 밑에 넣고, 컴포넌트가 기록한 해시와 대조한다.

    관계 분석은 문서 단위가 아니라서 `data/relation/` 바로 밑에 넣는다.
    대조 결과는 `checker`에 모으고 봉인을 막지 않는다. 돌려주는 목록은 manifest `files[]` 다.
    """
    files: list[dict[str, Any]] = []
    for run in runs:
        if run.folder == RELATION:
            folder = f"data/{RELATION}"
        elif run.doc_id is None:
            raise MissingDocId(f"{run.run_id}: 팩에 넣을 run 에 doc_id 가 없다")
        else:
            folder = f"data/{run.folder}/{run.doc_id}"
        prefix = prefix_of(run.output_uri)
        if prefix is None:
            raise MissingOutput(f"{run.run_id}: 성공한 run 에 output_uri 가 없다")
        manifest = MANIFESTS.get(run.folder or "")
        # 컴포넌트 manifest를 먼저 읽어야 나머지 파일의 기대값을 안다
        objects = sorted(storage.list(prefix), key=lambda o: (o.name != manifest, o.name))
        if not objects:
            raise MissingOutput(f"{run.run_id}: {prefix} 에 파일이 없다")
        stage = run.folder or ""
        expected = from_outputs(run.outputs, "callback")
        if manifest is not None and objects[0].name != manifest:
            checker.missing(stage, f"{folder}/{manifest}", Expected(None, None, "packager"))
        for obj in objects:
            _raise_if_cancelled(cancelled)
            path = f"{folder}/{obj.name}"
            if obj.name == manifest:
                with closing(storage.open(obj.uri)) as body:
                    data = body.read()  # manifest는 작아서 한 번에 읽는다
                sha = tar.add_stream(path, obj.size, io.BytesIO(data))
                listed = from_manifest(data, obj.name)
                if listed is None:
                    checker.unreadable(stage, path)
                else:
                    # manifest는 다른 파일의 기준이라 검사 대상이 아니다. 자기 해시도 null 이다
                    expected = listed
                    expected.pop(obj.name, None)
            else:
                with closing(storage.open(obj.uri)) as body:
                    sha = tar.add_stream(path, obj.size, body)
                found = expected.pop(obj.name, None) or _from_parents(run, obj.name, runs_by_id)
                checker.check(stage, path, hex_of(sha) or "", obj.size, found)
            role = "source" if run.folder == RAW else run.roles.get(obj.name)
            files.append(
                file_entry(path, role, run.component, run.run_id, run.doc_id, obj.size, sha)
            )
        for name, left in sorted(expected.items()):
            checker.missing(stage, f"{folder}/{name}", left)
    for issue in checker.issues:
        log.warning("무결성 검사 %s: %s", issue["kind"], issue["path"])
    return files


def _from_parents(run: Indexed, name: str, runs_by_id: Mapping[str, Indexed]) -> Expected | None:
    """목록 밖 파일을 부모 run의 콜백에서 찾는다. `gov.json`은 판 스냅샷 run이 낸 파일이다."""
    for parent_id in run.parents:
        parent = runs_by_id.get(parent_id)
        if parent is not None:
            found = from_outputs(parent.outputs, f"callback:{parent.run_id}").get(name)
            if found is not None:
                return found
    return None


def _add_metadata(
    tar: TarWriter,
    files: list[dict[str, Any]],
    *,
    target: Target,
    job: JobRow,
    lineage: IO[bytes],
    lineage_size: int,
    checker: Checker,
    created_at: datetime,
    clock: Callable[[], datetime],
    include_raw: bool,
    relation_status: str | None,
) -> None:
    """데이터 파일 뒤에 메타 파일 다섯을 쓰고, 앞의 셋을 `files`에 덧붙인다.

    순서를 바꿀 수 없다. manifest의 `files[]`는 앞의 메타 파일까지 담고, checksums.txt는
    manifest의 해시까지 담기 때문이다. checksums.txt 자신은 어디에도 기록되지 않는다.
    """
    # 데이터 파일만 들어 있을 때 골라야 메타 파일이 섞이지 않는다
    report_refs = [
        {"path": f["path"], "sha256": f["sha256"], "bytes": f["bytes"]}
        for f in files
        if f["path"].endswith("/validation_report.json")
    ]

    def add_listed(path: str, role: str, size: int, sha: str) -> None:
        files.append(file_entry(path, role, _PACKAGER, target.run_id, None, size, sha))

    lineage_sha = tar.add_stream("metadata/lineage.jsonl", lineage_size, lineage)
    add_listed("metadata/lineage.jsonl", "lineage", lineage_size, lineage_sha)
    # 데이터를 다 쓴 시각을 Job 완료 시각으로 적는다. Job은 발행이 남아 아직 진행 중이다
    job_json = _json(build_job(target, job, clock()))
    add_listed(
        "metadata/job.json", "job", len(job_json), tar.add_bytes("metadata/job.json", job_json)
    )
    quality = _json(checker.quality(report_refs))
    add_listed(
        "metadata/quality.json",
        "quality",
        len(quality),
        tar.add_bytes("metadata/quality.json", quality),
    )
    manifest = _json(
        build_manifest(
            target,
            job.title,
            created_at,
            files,
            include_raw=include_raw,
            relation_status=relation_status,
        )
    )
    manifest_sha = tar.add_bytes("manifest.json", manifest)
    checksums = checksums_text(
        [(f["sha256"], f["path"]) for f in files] + [(manifest_sha, "manifest.json")]
    )
    tar.add_bytes("checksums.txt", checksums)


def _mark_packaged(pending: IO[bytes], out: IO[bytes], packaged: set[str]) -> int:
    """조회 중에 쓴 lineage를 다시 읽어 `packaged`를 채운다. 최종 파일 크기를 돌려준다."""
    pending.seek(0)
    for raw in pending:
        record = json.loads(raw)
        record["packaged"] = record["run_id"] in packaged
        out.write(_line(record))
    size = out.tell()
    out.seek(0)
    return size


def _output(uri: str, name: str, size: int, sha: str, role: str) -> dict[str, Any]:
    return {"uri": uri, "name": name, "bytes": size, "sha256": sha, "role": role}


def _step(name: str, tool: str, started: datetime, ended: datetime) -> dict[str, Any]:
    return {
        "name": name,
        "tool": tool,
        "started_at": started.isoformat(timespec="seconds"),
        "ended_at": ended.isoformat(timespec="seconds"),
    }


def _line(record: dict[str, Any]) -> bytes:
    return (json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def _json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


__all__ = [
    "MissingDocId",
    "MissingOutput",
    "NothingToPack",
    "Sealed",
    "Source",
    "Superseded",
    "Target",
    "UnknownRun",
    "callback_status",
    "error_code_of",
    "prefix_of",
    "seal",
]
