"""job_finalize — Job 전체가 끝나면 «한 번에» 묶어서 배포한다.

⚠️ 설계 원안의 「배리어 없음」을 여기서만 되짚는다 — 이유는 `state.py` 모듈
docstring 에 있다. 파일 단위 컨베이어는 `ANALYZED`(또는 `FAILED`)에서 멈추고,
이 단계가 Job 전체를 보고 번들 하나를 만들어 배포한다.

번들 구조 — **파일마다 폴더로 나눈다.**

    job-{job_id}.tar.gz
    ├── manifest.json          Job 정보 + 파일별 상태 전부 (성공·실패 모두 나열)
    └── files/
        ├── {file_id}/
        │   ├── lineage.json
        │   ├── extract.json
        │   └── analyze.json
        └── ...                 실패한 파일은 폴더가 없다 — manifest 의 사유가 전부다
"""

from __future__ import annotations

import gzip
import io
import json
import tarfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from .. import lineage
from .. import uri as uri_rules
from ..adapters.destinations import open_destination
from ..adapters.storage import ObjectStore
from ..state import Job, JobFinalizeResult, PipelineFile
from .context import Context

SCHEMA_VERSION = 1


def finalize(ctx: Context, *, limit: int = 5) -> list[JobFinalizeResult]:
    """준비된 Job 을 최대 `limit` 개까지 마무리한다.

    단위가 파일이 아니라 Job 이다 — `limit` 기본값이 작은 이유는 Job 하나가
    이미 «파일 수백~수십만 건짜리 단위 작업»이기 때문이다.
    """
    store = ctx.require_store()
    job_ids = ctx.repo.claim_jobs_ready_to_finalize(
        limit=limit, run_ref=ctx.run_ref, stale_minutes=ctx.settings.stale_claim_minutes
    )
    return [_finalize_one(ctx, store, job_id) for job_id in job_ids]


def _finalize_one(ctx: Context, store: ObjectStore, job_id: int) -> JobFinalizeResult:
    job = ctx.repo.job(job_id)
    if job is None:  # 방어적 — 방금 선점한 job_id 는 반드시 있어야 한다
        return JobFinalizeResult(job_id=job_id)

    succeeded, failed = ctx.repo.finalize_candidates(job_id)
    generated_at = datetime.now(UTC)

    entries = _read_success_entries(ctx, store, job, succeeded, generated_at)
    manifest = _build_manifest(job=job, generated_at=generated_at, entries=entries, failed=failed)
    bundle = _build_tar(manifest, entries)

    bundle_uri = uri_rules.job_bundle_uri(ctx.settings.bucket, job_id)
    store.put_bytes(bundle_uri, bundle)

    destination = open_destination(job.dest_type, job.dest_config, store)
    delivered_uri = destination.send(f"job-{job_id}.tar.gz", bundle)

    ctx.repo.record_job_finalize(
        job_id=job_id,
        run_ref=ctx.run_ref,
        bundle_uri=bundle_uri,
        delivered_uri=delivered_uri,
        delivered_file_ids=[f.file_id for f in succeeded],
    )

    return JobFinalizeResult(
        job_id=job_id,
        delivered_count=len(succeeded),
        failed_count=len(failed),
        bundle_uri=bundle_uri,
    )


def _read_success_entries(
    ctx: Context,
    store: ObjectStore,
    job: Job,
    succeeded: list[PipelineFile],
    generated_at: datetime,
) -> list[dict]:
    """파일마다 lineage·extract·analyze 를 읽는다.

    DB 읽기(`repo.events`)는 «먼저, 직렬로» 끝낸다 — 연결은 스레드 안전하지
    않다. S3 읽기만 스레드풀로 병렬화한다.
    """
    events_by_file = {f.file_id: ctx.repo.events(f.file_id) for f in succeeded}

    def fetch(file: PipelineFile) -> dict:
        extract = store.get_bytes(file.extract_uri) if file.extract_uri else b"{}"
        analyze = store.get_bytes(file.analyze_uri) if file.analyze_uri else b"{}"
        return {"file": file, "extract": extract, "analyze": analyze}

    if not succeeded:
        fetched: list[dict] = []
    elif len(succeeded) == 1:
        fetched = [fetch(succeeded[0])]
    else:
        with ThreadPoolExecutor(max_workers=ctx.settings.worker_threads) as pool:
            fetched = list(pool.map(fetch, succeeded))

    for entry in fetched:
        file = entry["file"]
        #: 이 lineage.json 은 discover~analyze 까지만 담는다. 「Job 번들에
        #: 실렸다」는 사실은 manifest.json 이 정본이다 — 번들 자신의 URI를
        #: 번들 안의 파일이 미리 알 수는 없어서(순환), 여기서 package·deliver
        #: 단계를 억지로 채우지 않는다. DB 의 pipeline_file_event 에는
        #: record_job_finalize() 가 그 두 단계를 별도로 남긴다.
        doc = lineage.build(
            file=file, job=job, events=events_by_file[file.file_id], generated_at=generated_at
        )
        entry["lineage"] = lineage.dumps(doc)
    return fetched


def _build_manifest(
    *, job: Job, generated_at: datetime, entries: list[dict], failed: list[PipelineFile]
) -> dict:
    files: list[dict] = []
    for entry in entries:
        file = entry["file"]
        files.append(
            {
                "file_id": file.file_id,
                "source_uri": file.source_uri,
                "status": "included",
                "path": f"files/{file.file_id}/",
            }
        )
    for file in failed:
        files.append(
            {
                "file_id": file.file_id,
                "source_uri": file.source_uri,
                "status": "failed",
                "error": file.error,
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "job": {"job_id": job.job_id, "title": job.title, "dest_type": job.dest_type},
        "summary": {
            "total": len(entries) + len(failed),
            "delivered": len(entries),
            "failed": len(failed),
        },
        #: **파일별로 정리한다.** 성공·실패 구분 없이 하나의 목록에 전부
        #: 나열해야, 이 목록의 길이가 곧 Job 의 총 파일 수와 맞아떨어진다.
        "files": files,
        "generated_at": _stamp(generated_at),
    }


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _build_tar(manifest: dict, entries: list[dict]) -> bytes:
    """결정적으로 만든다 — mtime·uid·gid 를 0 으로 고정한다.

    같은 입력이면 항상 같은 바이트가 나와야 한다.
    """
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as archive:
        _add(archive, "manifest.json", _dumps(manifest))
        #: 파일마다 폴더로 나눈다 — 하나의 평평한 목록이 아니라, file_id 폴더
        #: 하나에 그 파일의 산출물 셋(리니지·추출·분석)이 다 들어 있다.
        for entry in entries:
            file_id = entry["file"].file_id
            _add(archive, f"files/{file_id}/lineage.json", entry["lineage"])
            _add(archive, f"files/{file_id}/extract.json", entry["extract"])
            _add(archive, f"files/{file_id}/analyze.json", entry["analyze"])
    #: gzip 헤더에도 시각이 들어간다. mtime=0 으로 눌러야 결정적이다.
    return gzip.compress(raw.getvalue(), mtime=0)


def _dumps(document: dict) -> bytes:
    return json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")


def _add(archive: tarfile.TarFile, name: str, payload: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(payload)
    info.mtime = 0
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    archive.addfile(info, io.BytesIO(payload))


__all__ = ["finalize"]
