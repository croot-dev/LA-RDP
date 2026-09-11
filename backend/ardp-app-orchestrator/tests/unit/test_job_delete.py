"""Job 삭제 — 끝난 것만 지운다. DB 없이 판정만 본다.

- `RUNNING` 은 409. 지우는 «동안»에도 센서가 그 run 을 집어 보내고 있고, 콜백은
  사라진 run_id 로 돌아온다
- 나머지 넷(`DRAFT` · `DONE` · `FAILED` · `CANCELED`)은 지운다
- 거절한 요청은 커밋하지 않는다
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest
from ardp_app_orchestrator.api import create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.state import Job, JobStatus
from fastapi.testclient import TestClient

DELETABLE = [JobStatus.DRAFT, JobStatus.DONE, JobStatus.FAILED, JobStatus.CANCELED]


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


class _Repo:
    def __init__(self, job: Job | None) -> None:
        self._job = job
        self.deleted: list[int] = []
        self.committed = 0

    def job(self, job_id):
        return self._job if self._job and self._job.job_id == job_id else None

    def delete_job(self, job_id):
        self.deleted.append(job_id)
        return True

    def commit(self):
        self.committed += 1


def _client(repo: _Repo) -> TestClient:
    @contextmanager
    def open_repo():
        yield repo

    return TestClient(create_app(_settings(), repo_factory=open_repo))


@pytest.mark.parametrize("status", DELETABLE)
def test_a_settled_job_is_deleted(status: JobStatus) -> None:
    repo = _Repo(Job(job_id=42, title="v1", status=status))

    response = _client(repo).delete("/jobs/42")

    assert response.status_code == 204
    assert repo.deleted == [42]
    assert repo.committed == 1


def test_a_running_job_is_refused() -> None:
    repo = _Repo(Job(job_id=42, title="v1", status=JobStatus.RUNNING))

    response = _client(repo).delete("/jobs/42")

    assert response.status_code == 409
    # 거절했으면 지우지도 커밋하지도 않는다.
    assert repo.deleted == []
    assert repo.committed == 0


def test_an_unknown_job_is_not_found() -> None:
    repo = _Repo(None)

    response = _client(repo).delete("/jobs/42")

    assert response.status_code == 404
    assert repo.deleted == []
    assert repo.committed == 0
