"""run 산출물 다운로드 URL 발급 검증. DB 없이 판정만 확인."""

from __future__ import annotations

from contextlib import contextmanager
from urllib.parse import urlsplit

import pytest
from ardp_app_orchestrator.api import create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.state import Job, JobStatus, Run, RunStatus
from ardp_app_orchestrator.storage import ObjectStore
from fastapi.testclient import TestClient

RUN_ID = "1f3c9a2e-7b41-5d8e-9c0a-3e5f2b7d4a61"
PREFIX = f"job/7/2/{RUN_ID}/"


def _settings(**overrides) -> OrchestratorSettings:
    values = {
        "pg_dsn": "postgresql://x:y@127.0.0.1:1/z",
        "orchestrator_callback_url": "http://orchestrator.test:3071",
        "callback_secret": "s",
        "s3_endpoint": "http://s3.internal.test:8333",
        "s3_presigned_url_host": "http://s3.public.test:8333",
        "s3_access_key": "k",
        "s3_secret_key": "s",
        "_env_file": None,
    }
    values.update(overrides)
    return OrchestratorSettings(**values)


class _Repo:
    def job(self, job_id):
        return Job(job_id=job_id, title="t", status=JobStatus.DONE) if job_id in (7, 8) else None

    def run(self, run_id):
        if run_id != RUN_ID:
            return None
        return Run(
            run_id=RUN_ID,
            job_id=7,
            module_id=1,
            status=RunStatus.COMPLETED,
            run_type="1-file",
            input_uri="/in/a.pdf",
            component_id=2,
        )


class _Store:
    def __init__(self, keys: set[str]) -> None:
        self.keys = keys

    def exists(self, bucket: str, key: str) -> bool:
        return key in self.keys

    def download_url(self, bucket: str, key: str, expires_in: int) -> str:
        return f"http://s3.public.test:8333/{bucket}/{key}?X-Amz-Expires={expires_in}"


def _client(store, settings: OrchestratorSettings | None = None) -> TestClient:
    @contextmanager
    def open_repo():
        yield _Repo()

    return TestClient(
        create_app(settings or _settings(), repo_factory=open_repo, object_store=store)
    )


def _get(client: TestClient, job_id: int, run_id: str, filename: str):
    return client.get(f"/jobs/{job_id}/runs/{run_id}/download", params={"filename": filename})


def test_a_file_under_the_run_gets_a_url() -> None:
    store = _Store({PREFIX + "result.pdf"})

    response = _get(_client(store), 7, RUN_ID, "result.pdf")

    assert response.status_code == 200
    assert response.json() == {
        "url": f"http://s3.public.test:8333/ardp/{PREFIX}result.pdf?X-Amz-Expires=300",
        "expires_in": 300,
    }


def test_a_sub_path_is_allowed() -> None:
    store = _Store({PREFIX + "assets/x.png"})

    response = _get(_client(store), 7, RUN_ID, "assets/x.png")

    assert response.status_code == 200
    assert f"/ardp/{PREFIX}assets/x.png" in response.json()["url"]


def test_expiry_comes_from_settings() -> None:
    store = _Store({PREFIX + "result.pdf"})
    client = _client(store, _settings(s3_presigned_url_expires_seconds=60))

    assert _get(client, 7, RUN_ID, "result.pdf").json()["expires_in"] == 60


@pytest.mark.parametrize(
    ("job_id", "run_id", "error"),
    [
        (99, RUN_ID, "모르는 job"),
        (7, "00000000-0000-0000-0000-000000000000", "모르는 run"),
        (8, RUN_ID, "그 job 에 없는 run"),
    ],
)
def test_unknown_job_or_run_is_404(job_id: int, run_id: str, error: str) -> None:
    response = _get(_client(_Store({PREFIX + "result.pdf"})), job_id, run_id, "result.pdf")

    assert response.status_code == 404
    assert response.json() == {"ok": False, "error": error}


def test_a_missing_file_is_404() -> None:
    response = _get(_client(_Store(set())), 7, RUN_ID, "result.pdf")

    assert response.status_code == 404
    assert response.json()["error"].startswith("그 run 에 없는 파일")


@pytest.mark.parametrize(
    "filename", ["../8/x.pdf", "a/../../x.pdf", "/abs.pdf", "a//b.pdf", "./a.pdf", "dir/"]
)
def test_a_filename_leaving_the_run_is_400(filename: str) -> None:
    store = _Store({PREFIX + "result.pdf"})

    response = _get(_client(store), 7, RUN_ID, filename)

    assert response.status_code == 400


def test_without_a_presigned_url_host_it_refuses() -> None:
    client = _client(_Store({PREFIX + "result.pdf"}), _settings(s3_presigned_url_host=""))

    response = _get(client, 7, RUN_ID, "result.pdf")

    assert response.status_code == 503


def test_the_real_store_signs_with_the_presigned_url_host() -> None:
    """서명은 로컬 계산이라 네트워크 없이 확인 가능."""
    url = ObjectStore(_settings()).download_url("ardp", PREFIX + "result.pdf", 300)

    parts = urlsplit(url)
    assert parts.netloc == "s3.public.test:8333"
    assert parts.path == f"/ardp/{PREFIX}result.pdf"
    assert "X-Amz-Expires=300" in parts.query
