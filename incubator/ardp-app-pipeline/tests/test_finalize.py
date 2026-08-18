"""job_finalize — 설계에서 유일하게 배리어를 되짚는 지점.

인프라 없이 검증한다. 오브젝트 스토리지는 딕셔너리 기반 가짜를 쓰고,
배포 목적지는 «순수 파이썬»인 `LocalDirectory` 를 실제 tmp_path 에 그대로
쓴다 — 로컬 파일시스템은 흉내낼 이유가 없다.
"""

from __future__ import annotations

import json
import tarfile
from dataclasses import dataclass, field

from ardp.app.pipeline.settings import PipelineSettings
from ardp.app.pipeline.stages.context import Context
from ardp.app.pipeline.stages.finalize import finalize
from ardp.app.pipeline.state import Job, JobStatus, PipelineFile, Status


class FakeStore:
    """`put_bytes`/`get_bytes` 만 흉내낸다 — finalize 가 쓰는 것이 그뿐이다."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_bytes(self, uri: str, payload: bytes) -> str:
        self.objects[uri] = payload
        return uri

    def get_bytes(self, uri: str) -> bytes:
        return self.objects[uri]


@dataclass
class FakeRepo:
    """호출을 기록한다. `record_job_finalize` 에 무엇이 왔는지가 검증의 핵심이다."""

    jobs: dict[int, Job] = field(default_factory=dict)
    files_by_job: dict[int, list[PipelineFile]] = field(default_factory=dict)
    ready_job_ids: list[int] = field(default_factory=list)
    finalized: list[dict] = field(default_factory=list)

    def claim_jobs_ready_to_finalize(self, *, limit, run_ref, stale_minutes):
        return self.ready_job_ids[:limit]

    def job(self, job_id):
        return self.jobs.get(job_id)

    def finalize_candidates(self, job_id):
        files = self.files_by_job.get(job_id, [])
        succeeded = [f for f in files if f.status is Status.ANALYZED]
        failed = [f for f in files if f.status is Status.FAILED]
        return succeeded, failed

    def events(self, file_id):
        return []

    def record_job_finalize(self, **kwargs):
        self.finalized.append(kwargs)


def make_file(file_id: int, status: Status, **kwargs) -> PipelineFile:
    return PipelineFile(
        file_id=file_id,
        job_id=1,
        connection_id=1,
        source="local",
        source_uri=f"file://local/{file_id}.txt",
        status=status,
        **kwargs,
    )


def make_ctx(repo: FakeRepo, store: FakeStore) -> Context:
    return Context(repo=repo, settings=PipelineSettings(), run_ref="test", store=store)


def test_no_ready_jobs_does_nothing() -> None:
    ctx = make_ctx(FakeRepo(), FakeStore())
    assert finalize(ctx) == []


def test_success_and_failure_land_in_one_bundle(tmp_path) -> None:
    """**설계의 핵심 요구.** Job 하나가 끝나면 성공·실패를 한 번에 묶는다."""
    store = FakeStore()
    store.put_bytes("s3://ardp/job/1/extract/1/a.txt", b'{"e": 1}')
    store.put_bytes("s3://ardp/job/1/analyze/1/a.txt", b'{"a": 1}')

    job = Job(
        job_id=1,
        title="스케일 테스트",
        status=JobStatus.FINALIZING,
        dest_type="file",
        dest_config={"path": str(tmp_path)},
        file_count=2,
    )
    files = [
        make_file(
            1,
            Status.ANALYZED,
            extract_uri="s3://ardp/job/1/extract/1/a.txt",
            analyze_uri="s3://ardp/job/1/analyze/1/a.txt",
        ),
        make_file(2, Status.FAILED, error="TimeoutError: 외주가 응답하지 않았다"),
    ]
    repo = FakeRepo(jobs={1: job}, files_by_job={1: files}, ready_job_ids=[1])

    results = finalize(make_ctx(repo, store))

    assert len(results) == 1
    assert (results[0].delivered_count, results[0].failed_count) == (1, 1)

    delivered = tmp_path / "job-1.tar.gz"
    assert delivered.exists(), "목적지에 한 개의 Job 번들만 놓여야 한다"

    with tarfile.open(delivered) as archive:
        manifest = json.loads(archive.extractfile("manifest.json").read())
        assert manifest["summary"] == {"total": 2, "delivered": 1, "failed": 1}

        succeeded_entry = next(f for f in manifest["files"] if f["file_id"] == 1)
        assert succeeded_entry["status"] == "included"
        assert succeeded_entry["path"] == "files/1/"

        failed_entry = next(f for f in manifest["files"] if f["file_id"] == 2)
        assert failed_entry["status"] == "failed"
        assert "TimeoutError" in failed_entry["error"]

        extract = json.loads(archive.extractfile("files/1/extract.json").read())
        assert extract == {"e": 1}

    assert repo.finalized[0]["delivered_file_ids"] == [1], (
        "실패한 파일은 DELIVERED 로 전이하면 안 된다"
    )


def test_a_fully_failed_job_still_delivers_a_manifest_only_bundle(tmp_path) -> None:
    """성공이 0건이어도 「이 Job은 이렇게 실패했다」는 기록은 배포되어야 한다."""
    job = Job(
        job_id=2,
        title="전부 실패",
        status=JobStatus.FINALIZING,
        dest_type="file",
        dest_config={"path": str(tmp_path)},
        file_count=1,
    )
    files = [make_file(9, Status.FAILED, error="boom")]
    repo = FakeRepo(jobs={2: job}, files_by_job={2: files}, ready_job_ids=[2])

    results = finalize(make_ctx(repo, FakeStore()))

    assert (results[0].delivered_count, results[0].failed_count) == (0, 1)
    with tarfile.open(tmp_path / "job-2.tar.gz") as archive:
        names = archive.getnames()
        assert "manifest.json" in names
        assert not any(n.startswith("files/") for n in names), "실패한 파일은 폴더가 없어야 한다"


def test_the_bundle_key_is_deterministic_by_job_id() -> None:
    """크래시 후 재시도해도 같은 자리에 덮어쓴다 — file_id 기반 URI 와 같은 이유."""
    from ardp.app.pipeline import uri

    assert uri.job_bundle_uri("ardp-bundle", 42) == uri.job_bundle_uri("ardp-bundle", 42)
    assert uri.job_bundle_uri("ardp-bundle", 42) != uri.job_bundle_uri("ardp-bundle", 43)
