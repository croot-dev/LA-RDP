"""실제 SeaweedFS 에서 멀티파트 업로드 · 취소 · 봉인 전체를 확인한다."""

from __future__ import annotations

import hashlib
import io
import os
import tarfile
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest
from ardp_packager.bundling.contents import JobRow, RunRow
from ardp_packager.bundling.workflow import Target, seal
from ardp_packager.storage import S3Storage

BUCKET = "packager-test"
AT = datetime(2026, 10, 13, tzinfo=UTC)


@pytest.fixture(scope="module")
def storage(test_settings) -> S3Storage:
    endpoint = test_settings.test_s3_endpoint
    if not endpoint:
        pytest.skip("ARDP_TEST_S3_ENDPOINT 가 없다")
    try:
        httpx.get(endpoint, timeout=3)
    except httpx.HTTPError:
        pytest.skip(f"SeaweedFS 에 접속할 수 없다: {endpoint}. .env.test 주석 참고")
    store = S3Storage(endpoint=endpoint, access_key="x", secret_key="x", region="us-east-1")
    try:
        store._client.create_bucket(Bucket=BUCKET)
    except (
        store._client.exceptions.BucketAlreadyOwnedByYou,
        store._client.exceptions.BucketAlreadyExists,
    ):
        pass  # SeaweedFS 는 두 번째 실행부터 BucketAlreadyExists 를 돌려준다
    return store


def _row(run_id: str, component: str, module: str, uri: str, parents: tuple[str, ...]) -> RunRow:
    return RunRow(
        run_id,
        component,
        module,
        "COMPLETED",
        1,
        "/upload/a.pdf",
        uri,
        "t",
        None,
        AT,
        AT,
        parents,
        doc_id="raw-1",
    )


class _Source:
    def __init__(self, rows: list[RunRow]) -> None:
        self.rows = rows

    def job(self, job_id: int) -> JobRow:
        return JobRow("s3 통합", {}, AT)

    def runs(self, job_id: int) -> Iterator[RunRow]:
        yield from self.rows

    def first_requested_at(self, run_id: str) -> datetime:
        return AT


def test_abort_leaves_no_object(storage: S3Storage) -> None:
    uri = f"s3://{BUCKET}/abort/{uuid4()}.bin"
    upload_id = storage.start_multipart(uri)
    storage.upload_part(uri, upload_id, 1, os.urandom(5 * 1024 * 1024))

    storage.abort_multipart(uri, upload_id)

    assert storage.list(uri.rsplit("/", 1)[0] + "/") == []


def test_seal_uploads_a_multipart_tarball(storage: S3Storage) -> None:
    job = f"s3://{BUCKET}/job/81"
    big = os.urandom(12 * 1024 * 1024)  # 5MB 조각 3개 이상이 된다
    raw = _row("raw-1", "ardp-connector", "main", f"{job}/1/raw-1/원본 파일.pdf", ())
    ext = _row("ext-1", "ardp-extractor", "main", f"{job}/2/ext-1/document.json", ("raw-1",))
    sem = _row(
        "sem-1",
        "ardp-domain-context-semantic",
        "semantic_analysis",
        f"{job}/3/sem-1/items.jsonl",
        ("ext-1",),
    )
    storage.put(raw.output_uri, big)
    storage.put(ext.output_uri, b'{"doc": 1}')
    storage.put(sem.output_uri, b'{"item": 1}\n')
    target = Target.of(f"{job}/7/{uuid4()}/")

    sealed = seal(
        target,
        _Source([raw, ext, sem]),
        storage,
        version="t",
        part_size=5 * 1024 * 1024,
        include_raw=True,
    )

    with closing(storage.open(sealed.tar_uri)) as body:
        blob = body.read()
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        pdf = tar.extractfile(f"{sealed.root}/data/raw/raw-1/원본 파일.pdf").read()
    assert hashlib.sha256(pdf).hexdigest() == hashlib.sha256(big).hexdigest()
    assert "sha256:" + hashlib.sha256(blob).hexdigest() == sealed.outputs[0]["sha256"]


def test_abort_stale_and_delete(storage: S3Storage) -> None:
    uri = f"s3://{BUCKET}/stale/{uuid4()}.tar.gz"
    storage.start_multipart(uri)

    storage.abort_stale(uri)

    bucket, key = uri[len("s3://") :].split("/", 1)
    left = storage._client.list_multipart_uploads(Bucket=bucket, Prefix=key).get("Uploads", [])
    assert left == []

    storage.put(uri, b"x")
    storage.delete(uri)
    assert storage.list(uri.rsplit("/", 1)[0] + "/") == []
