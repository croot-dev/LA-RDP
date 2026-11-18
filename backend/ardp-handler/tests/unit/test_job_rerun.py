"""Job 재시작 — 끝난 Job 만, 새 Job 은 옛 Job 을 잇고 바로 시작하며, 대상이 없으면 남기지 않는다.

DB 없이 판정과 호출 순서만 본다. 사본 복사와 `run_id` 재계산(SQL)은
`integration-tests/test_job_rerun_copies.py` 가 실제 Postgres 에서 본다.
"""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace

import pytest
from ardp_handler.api import create_app
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.state import Job, JobStatus
from fastapi.testclient import TestClient

SETTLED = [JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELED]


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        handler_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


class _Repo:
    def __init__(self, job: Job | None, *, targets: int = 3, destination: bool = True) -> None:
        self._job = job
        self._targets = targets
        self._destination = destination
        self.created: list[dict] = []
        self.registered: list[dict] = []
        self.started: list[int] = []
        self.committed = self.rolled_back = 0

    def job(self, job_id):
        return self._job if self._job and self._job.job_id == job_id else None

    def module(self, component_nm, module_nm):
        return SimpleNamespace(module_id=2, component_id=3)

    def destination_of(self, job_id):
        return object() if self._destination else None

    def create_job(self, **values):
        self.created.append(values)
        return 57

    def copy_connections(self, from_job_id, to_job_id):
        return {11: 21, 12: 22}

    def register_rerun_targets(self, **values):
        self.registered.append(values)
        return self._targets

    def start_job(self, job_id):
        self.started.append(job_id)
        return True

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1


def _client(repo: _Repo) -> TestClient:
    @contextmanager
    def open_repo():
        yield repo

    return TestClient(create_app(_settings(), repo_factory=open_repo))


def _job(status: JobStatus) -> Job:
    return Job(
        job_id=42,
        title="v1",
        status=status,
        parameters={"domain_code": "VOC"},
        priority=5,
        review_stages=("semantic",),
    )


@pytest.mark.parametrize("status", SETTLED)
def test_a_settled_job_becomes_a_new_running_job_that_supersedes_it(status: JobStatus) -> None:
    repo = _Repo(_job(status))

    response = _client(repo).post("/jobs/42/rerun")

    assert response.status_code == 201, response.text
    assert repo.started == [57], "만들기만 하고 시작하지 않았다"
    assert response.json() == {
        "job_id": 57,
        "status": "RUNNING",
        "file_count": 3,
        "supersedes_job_id": 42,
    }
    assert repo.created == [
        {
            "title": "v1",
            "parameters": {"domain_code": "VOC"},
            "supersedes_job_id": 42,
            "priority": 5,
            "review_stages": ("semantic",),
        }
    ]
    (registered,) = repo.registered
    assert (registered["from_job_id"], registered["job_id"]) == (42, 57)
    assert registered["connection_map"] == {11: 21, 12: 22}
    assert repo.committed == 1


def test_an_empty_body_keeps_the_old_name() -> None:
    repo = _Repo(_job(JobStatus.DONE))

    assert _client(repo).post("/jobs/42/rerun", json={}).status_code == 201
    assert repo.created[0]["title"] == "v1"


def test_swagger_prefills_an_empty_body() -> None:
    """Swagger 는 예시로 본문 칸을 채운다 — 이름 예시면 그대로 실행돼 그 이름이 붙는다."""
    schema = _client(_Repo(None)).get("/openapi.json").json()["components"]["schemas"]["RerunIn"]

    assert schema["examples"] == [{}]
    assert "examples" not in schema["properties"]["job_name"]


def test_only_the_name_can_change() -> None:
    repo = _Repo(_job(JobStatus.DONE))

    response = _client(repo).post("/jobs/42/rerun", json={"job_name": "v2"})

    assert response.status_code == 201, response.text
    created = repo.created[0]
    assert (created["title"], created["parameters"], created["priority"]) == (
        "v2",
        {"domain_code": "VOC"},
        5,
    )


@pytest.mark.parametrize(
    "body", [{"parameters": {"domain_code": "QA"}}, {"priority": -3}, {"job_name": ""}]
)
def test_anything_but_a_name_is_refused(body: dict) -> None:
    """옵션 · 우선순위는 받지 않는다 — 조용히 버리면 바뀐 줄 안다."""
    repo = _Repo(_job(JobStatus.DONE))

    assert _client(repo).post("/jobs/42/rerun", json=body).status_code == 422
    assert repo.created == []


@pytest.mark.parametrize("status", [JobStatus.DRAFT, JobStatus.RUNNING])
def test_an_unsettled_job_is_refused(status: JobStatus) -> None:
    repo = _Repo(_job(status))

    response = _client(repo).post("/jobs/42/rerun")

    assert response.status_code == 409
    assert repo.created == [] and repo.committed == 0


def test_an_unknown_job_is_404() -> None:
    assert _client(_Repo(None)).post("/jobs/42/rerun").status_code == 404


def test_a_job_without_a_destination_copy_is_refused() -> None:
    repo = _Repo(_job(JobStatus.DONE), destination=False)

    assert _client(repo).post("/jobs/42/rerun").status_code == 409
    assert repo.created == []


def test_no_targets_leaves_no_job_behind() -> None:
    repo = _Repo(_job(JobStatus.DONE), targets=0)

    response = _client(repo).post("/jobs/42/rerun")

    assert response.status_code == 409
    assert repo.rolled_back == 1 and repo.committed == 0
    assert repo.started == []
