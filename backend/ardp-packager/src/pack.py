"""봉인. 대상 run 을 골라 tar.gz 하나와 메타 파일 5개를 만든다 (설계서 §2 · §4)."""

from __future__ import annotations

import io
import json
import logging
import re
import tempfile
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, timezone
from typing import IO, Any, Protocol

from .archive import PART_SIZE, MultipartUpload, TarWriter
from .contents import (
    COMPLETED,
    EXTRACT,
    FAILED,
    MANIFESTS,
    RAW,
    RELATION,
    SEMANTIC,
    Indexed,
    JobRow,
    RunRow,
    index_entry,
    lineage_record,
    select_documents,
)
from .integrity import Checker, Expected, from_manifest, from_outputs, hex_of
from .storage import Storage

_RUN_PREFIX = re.compile(
    r"^s3://[^/]+/job/(?P<job>\d+)/(?P<component>\d+)/(?P<run>[0-9a-f-]{36})/$"
)
_PACKAGER = "ardp-packager"
#: 팩 파일 이름의 시각대. 한국은 서머타임이 없어 고정 오프셋으로 충분하다.
_KST = timezone(timedelta(hours=9), "KST")
log = logging.getLogger(_PACKAGER)


class Source(Protocol):
    """봉인 대상 run 을 읽는 쪽. 운영은 `db.Database`, 테스트와 `demo` 는 메모리 구현이다."""

    def job(self, job_id: int) -> JobRow: ...
    def runs(self, job_id: int) -> Iterator[RunRow]: ...
    def first_requested_at(self, run_id: str) -> datetime | None: ...


@dataclass(frozen=True)
class Target:
    """`output_uri` 에서 읽은 봉인 대상. 요청 본문에 job_id · run_id 가 없어 경로에서 읽는다."""

    job_id: int
    component_id: int
    run_id: str
    prefix: str

    @classmethod
    def of(cls, output_uri: str) -> Target:
        m = _RUN_PREFIX.match(output_uri)
        if not m:
            raise ValueError(
                "output_uri 가 run 프리픽스 모양(s3://…/job/{job}/{component}/{run}/)이 "
                f"아니다: {output_uri!r}"
            )
        return cls(int(m["job"]), int(m["component"]), m["run"], output_uri)

    def pack_name(self, requested_at: datetime) -> str:
        """팩 파일 이름(확장자 제외)이자 tar 안 최상위 폴더 이름.

        목적지 폴더에서 언제 만든 팩인지 보이게 시각을 붙인다. 같은 Job 의 팩을 한곳에 풀어도
        폴더가 겹치지 않는다.
        """
        return f"{self.job_id}_{requested_at.astimezone(_KST):%Y%m%d%H%M%S}"

    @property
    def job_prefix(self) -> str:
        return self.prefix.split("/job/", 1)[0] + f"/job/{self.job_id}/"


class NothingToPack(RuntimeError):
    """semantic 까지 성공한 문서가 없다."""


class Superseded(RuntimeError):
    """같은 run 의 새 시도가 들어와 이 봉인을 중단한다. 콜백은 새 시도가 보낸다."""


class MissingOutput(RuntimeError):
    """성공한 run 인데 산출물 위치가 없거나 그 폴더가 비어 있다."""


class UnknownRun(RuntimeError):
    """봉인 run 의 요청 시각을 찾을 수 없다. 팩 이름을 정할 수 없다."""


class MissingDocId(RuntimeError):
    """팩에 넣을 run 에 `doc_id` 가 없다. 폴더 이름을 정할 수 없다."""


@dataclass(frozen=True)
class Sealed:
    """봉인 결과. 콜백 `status_msg` 의 재료다."""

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
    #: 무결성 검사 건수 요약. 상세는 팩 안 `metadata/quality.json` 에 있다.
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
    """대상 run 을 조회하고 선택한 문서의 파일을 tar.gz 로 봉인한다.

    `include_raw` 가 거짓이면 수집 원본(`data/raw`)은 넣지 않는다. 문서 선택 규칙은 같다.
    관계 분석은 Job 당 run 하나라 성공한 run 의 폴더를 `data/relation/` 에 통째로 넣는다.
    성공한 run 이 없으면 빈 `data/relation/` 을 두고 manifest 에 상태를 적는다.

    Raises:
        NothingToPack: 포함할 문서가 0건이다.
        MissingOutput: 포함할 run 의 산출물이 없다. 업로드는 취소된다.
        MissingDocId: 포함할 run 에 `doc_id` 가 없다. 업로드는 취소된다.
        UnknownRun: 봉인 run 의 요청 시각이 없다. 업로드를 시작하지 않는다.
        SizeMismatch: S3 목록과 실제 읽은 크기가 다르다. 업로드는 취소된다.
        Superseded: `cancelled()` 가 참이 되었다. 업로드는 취소되고 메타 파일은 쓰지 않는다.
    """
    tool = f"{_PACKAGER}/{version}"
    query_started = clock()
    # 재시도해도 이름이 같도록 첫 시도의 요청 시각을 쓴다
    requested_at = source.first_requested_at(target.run_id)
    if requested_at is None:
        raise UnknownRun(f"{target.run_id}: 봉인 run 의 요청 시각이 없다")
    name = target.pack_name(requested_at)
    job = source.job(target.job_id)
    entries = []
    with tempfile.TemporaryFile() as pending, tempfile.TemporaryFile() as lineage:
        for run in source.runs(target.job_id):
            if run.run_id == target.run_id:
                continue  # 봉인 중인 자기 run 은 기록하지 않는다
            entries.append(index_entry(run))
            pending.write(_line(lineage_record(run, target.job_id)))
        steps = [_step("select_documents", tool, query_started, clock())]

        documents = select_documents(entries)
        if not documents:
            raise NothingToPack("봉인 대상 문서 없음")
        packed = [r for d in documents for r in d.runs if include_raw or r.folder != RAW]
        relation, relation_status = _relation(entries)
        if relation is not None:
            packed.append(relation)
        packaged = {r.run_id for r in packed}
        lineage_size = _mark_packaged(pending, lineage, packaged)

        archive_started = clock()
        tar_uri = f"{target.prefix}{name}.tar.gz"
        storage.abort_stale(tar_uri)
        upload = MultipartUpload(storage, tar_uri, part_size=part_size)
        checker = Checker()
        try:
            tar = TarWriter(upload, name, mtime=archive_started.timestamp())
            by_id = {e.run_id: e for e in entries}
            files = _add_runs(tar, storage, packed, cancelled, checker, by_id)
            report_refs = [
                {"path": f["path"], "sha256": f["sha256"], "bytes": f["bytes"]}
                for f in files
                if f["path"].endswith("/validation_report.json")
            ]
            if relation is None:
                tar.add_dir(f"data/{RELATION}")
            lineage_sha = tar.add_stream("metadata/lineage.jsonl", lineage_size, lineage)
            files.append(
                _file(
                    "metadata/lineage.jsonl",
                    "lineage",
                    _PACKAGER,
                    target.run_id,
                    None,
                    lineage_size,
                    lineage_sha,
                )
            )
            # 데이터를 다 쓴 시각을 Job 완료 시각으로 적는다. Job 은 발행이 남아 아직 진행 중이다
            job_json = _json(build_job(target, job, clock()))
            job_sha = tar.add_bytes("metadata/job.json", job_json)
            files.append(
                _file(
                    "metadata/job.json",
                    "job",
                    _PACKAGER,
                    target.run_id,
                    None,
                    len(job_json),
                    job_sha,
                )
            )
            quality = _json(checker.quality(report_refs))
            quality_sha = tar.add_bytes("metadata/quality.json", quality)
            files.append(
                _file(
                    "metadata/quality.json",
                    "quality",
                    _PACKAGER,
                    target.run_id,
                    None,
                    len(quality),
                    quality_sha,
                )
            )
            manifest = _json(
                build_manifest(
                    target,
                    job.title,
                    archive_started,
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
            tar.close()
            _check(cancelled)
            tar_sha = upload.complete()
        except BaseException:
            try:
                upload.abort()
            except Exception:  # noqa: BLE001  원래 실패 원인을 가리지 않는다
                log.exception("업로드 취소 실패 %s", tar_uri)
            raise
        steps.append(_step("build_bundle", tool, archive_started, clock()))

    # 메타 파일은 tar 안에만 둔다. S3 에 같은 내용의 사본을 따로 올리지 않는다.
    outputs = [_output(tar_uri, f"{name}.tar.gz", upload.bytes, tar_sha, "primary")]
    collected = len({e.run_id for e in entries if e.folder == RAW})
    return Sealed(
        tar_uri,
        name,
        outputs,
        len(documents),
        len(entries),
        steps,
        documents_excluded=collected - len(documents),
        relation="included" if relation_status is None else relation_status,
        integrity=checker.summary(),
    )


def build_job(target: Target, job: JobRow, completed_at: datetime) -> dict[str, Any]:
    """`metadata/job.json`. `parameters` 는 `orc_job.parameters` 를 그대로 옮긴다."""
    return {
        "job_id": target.job_id,
        "title": job.title,
        "parameters": job.parameters,
        "created_at": job.created_at.isoformat(timespec="seconds"),
        "completed_at": completed_at.isoformat(timespec="seconds"),
    }


def build_manifest(
    target: Target,
    title: str,
    created_at: datetime,
    files: list[dict[str, Any]],
    *,
    include_raw: bool = False,
    relation_status: str | None = "not_run",
) -> dict[str, Any]:
    """`relation_status` 가 None 이면 관계 분석을 넣은 것이고, 아니면 그 값을 그대로 적는다."""

    def component(folder: str) -> dict[str, int]:
        mine = [f for f in files if f["path"].startswith(f"data/{folder}/")]
        return {"runs": len({f["run_id"] for f in mine}), "files": len(mine)}

    return {
        "dataset_id": target.job_id,
        "dataset_name": title,
        "version": target.run_id,
        "job_id": target.job_id,
        "created_at": created_at.isoformat(timespec="seconds"),
        "components": {
            RAW: component(RAW) if include_raw else "not_included",
            EXTRACT: component(EXTRACT),
            SEMANTIC: component(SEMANTIC),
            RELATION: component(RELATION) if relation_status is None else relation_status,
            "ground_truth": "not_run",
            "splits": "not_run",
        },
        "dependencies": [],
        "files": files,
    }


def checksums_text(entries: Iterable[tuple[str, str]]) -> bytes:
    """`sha256sum -c` 형식. 해시는 접두사 없이 64자, 공백 2칸, 경로 순서다."""
    return "".join(f"{sha.removeprefix('sha256:')}  {path}\n" for sha, path in entries).encode(
        "utf-8"
    )


def callback_status(sealed: Sealed, target: Target) -> str:
    """콜백 `status_msg` (LINEAGE_INFO). `inputs` 는 목록 대신 요약만 포함한다 (설계서 §4.2)."""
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
    """run 의 S3 폴더. 콜백 `output_uri` 는 대표 파일 하나라 그 파일의 폴더를 쓴다."""
    if not output_uri or not output_uri.startswith("s3://"):
        return None
    return output_uri if output_uri.endswith("/") else output_uri.rsplit("/", 1)[0] + "/"


def _check(cancelled: Callable[[], bool]) -> None:
    if cancelled():
        raise Superseded("같은 run 의 새 시도가 들어와 봉인을 중단했다")


def _relation(entries: list[Indexed]) -> tuple[Indexed | None, str | None]:
    """넣을 관계 분석 run 과 manifest 상태. 성공한 run 이 있으면 `(run, None)` 이다."""
    runs = sorted((e for e in entries if e.folder == RELATION), key=lambda e: e.run_id)
    completed = [e for e in runs if e.status == COMPLETED]
    if completed:
        return completed[0], None
    return None, "failed" if any(e.status == FAILED for e in runs) else "not_run"


def _add_runs(
    tar: TarWriter,
    storage: Storage,
    runs: list[Indexed],
    cancelled: Callable[[], bool],
    checker: Checker,
    by_id: Mapping[str, Indexed],
) -> list[dict[str, Any]]:
    """run 폴더의 파일을 `data/{단계}/{doc_id}/` 밑에 넣고, 신고된 해시와 대조한다.

    관계 분석은 문서 단위가 아니라서 `data/relation/` 바로 밑에 넣는다.
    대조 결과는 `checker` 에 모으고 봉인을 막지 않는다.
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
        # 컴포넌트 manifest 를 먼저 읽어야 나머지 파일의 기대값을 안다
        objects = sorted(storage.list(prefix), key=lambda o: (o.name != manifest, o.name))
        if not objects:
            raise MissingOutput(f"{run.run_id}: {prefix} 에 파일이 없다")
        stage = run.folder or ""
        expected = from_outputs(run.outputs, "callback")
        if manifest is not None and objects[0].name != manifest:
            checker.missing(stage, f"{folder}/{manifest}", Expected(None, None, "packager"))
        for obj in objects:
            _check(cancelled)
            path = f"{folder}/{obj.name}"
            if obj.name == manifest:
                with closing(storage.open(obj.uri)) as body:
                    data = body.read()  # manifest 는 작아서 한 번에 읽는다
                sha = tar.add_stream(path, obj.size, io.BytesIO(data))
                listed = from_manifest(data, obj.name)
                if listed is None:
                    checker.unreadable(stage, path)
                else:
                    # manifest 는 다른 파일의 기준이라 검사 대상이 아니다. 자기 해시도 null 이다
                    expected = listed
                    expected.pop(obj.name, None)
            else:
                with closing(storage.open(obj.uri)) as body:
                    sha = tar.add_stream(path, obj.size, body)
                found = expected.pop(obj.name, None) or _from_parents(run, obj.name, by_id)
                checker.check(stage, path, hex_of(sha) or "", obj.size, found)
            role = "source" if run.folder == RAW else run.roles.get(obj.name)
            files.append(_file(path, role, run.component, run.run_id, run.doc_id, obj.size, sha))
        for name, left in sorted(expected.items()):
            checker.missing(stage, f"{folder}/{name}", left)
    for issue in checker.issues:
        log.warning("무결성 검사 %s: %s", issue["kind"], issue["path"])
    return files


def _from_parents(run: Indexed, name: str, by_id: Mapping[str, Indexed]) -> Expected | None:
    """목록 밖 파일을 부모 run 의 콜백에서 찾는다. `gov.json` 은 판 스냅샷 run 이 낸 파일이다."""
    for parent_id in run.parents:
        parent = by_id.get(parent_id)
        if parent is not None:
            found = from_outputs(parent.outputs, f"callback:{parent.run_id}").get(name)
            if found is not None:
                return found
    return None


def _mark_packaged(pending: IO[bytes], out: IO[bytes], packaged: set[str]) -> int:
    """조회 중에 쓴 lineage 를 다시 읽어 `packaged` 를 채운다. 최종 파일 크기를 돌려준다."""
    pending.seek(0)
    for raw in pending:
        record = json.loads(raw)
        record["packaged"] = record["run_id"] in packaged
        out.write(_line(record))
    size = out.tell()
    out.seek(0)
    return size


def _file(
    path: str,
    role: str | None,
    component: str,
    run_id: str,
    doc_id: str | None,
    size: int,
    sha: str,
) -> dict[str, Any]:
    """`manifest.json` 의 `files[]` 항목. 해시는 다른 manifest 처럼 접두사 없는 hex 다."""
    return {
        "path": path,
        "role": role,
        "component": component,
        "run_id": run_id,
        "doc_id": doc_id,
        "bytes": size,
        "sha256": sha.removeprefix("sha256:"),
    }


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
    "MissingOutput",
    "NothingToPack",
    "Sealed",
    "Source",
    "Superseded",
    "Target",
    "build_job",
    "build_manifest",
    "callback_status",
    "checksums_text",
    "prefix_of",
    "seal",
]
