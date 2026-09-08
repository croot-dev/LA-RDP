"""데이터의 버전 — Job 의 사슬과 재발행 (`OR-IF-008` · `OR-IF-009`). DB 없이 판정만 본다.

- 「현재」는 저장하지 않고 계산한다 — 같은 목적지 중 마지막으로 발행된 것
- 재발행은 «성공한 발행 run» 에만, Job 이 `DONE` 일 때만, 열린 시도가 없을 때만 연다
- 재발행은 열어 둘 뿐 보내지 않는다 — 보내는 것은 dispatch 센서다
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from ardp_app_orchestrator.api import create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.state import Job, JobStatus, JobVersion, Run, RunStatus, RunType
from fastapi.testclient import TestClient

T0 = datetime(2026, 9, 8, 9, 0, tzinfo=UTC)
PUBLISH = "6c1e2d3f-4a5b-5c6d-8e7f-9a0b1c2d3e4f"


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        orchestrator_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


def _publishing(status: RunStatus, attempt_seq: int = 1) -> Run:
    return Run(
        run_id=PUBLISH,
        job_id=42,
        component_id=7,
        module_id=6,
        component_nm="ardp-packager",
        module_nm="publishing",
        run_type=RunType.N_FILE,
        input_uri="s3://ardp/job/42/bundle.tar.gz",
        status=status,
        attempt_seq=attempt_seq,
        job_connection_id=9,
    )


class _Repo:
    def __init__(self, job: Job | None, runs: list[Run], versions: list[JobVersion] = ()):
        self._job, self._runs, self._versions = job, runs, list(versions)
        self.republished: list[Run] = []
        self.resumed: list[int] = []
        self.committed = 0
        self.open_attempt = False

    def job(self, job_id):
        return self._job if self._job and self._job.job_id == job_id else None

    def module(self, component_nm, module_nm):
        return SimpleNamespace(module_id=6)

    def stage_runs(self, job_id, module_id):
        return list(self._runs)

    def republish(self, run):
        self.republished.append(run)
        return None if self.open_attempt else run.attempt_seq + 1

    def resume_job(self, job_id):
        self.resumed.append(job_id)
        return True

    def job_versions(self, job_id, *, component_nm, module_nm):
        assert (component_nm, module_nm) == ("ardp-packager", "publishing")
        return list(self._versions)

    def commit(self):
        self.committed += 1


def _client(repo: _Repo) -> TestClient:
    @contextmanager
    def open_repo():
        yield repo

    return TestClient(create_app(_settings(), repo_factory=open_repo))


def _job(status: JobStatus = JobStatus.DONE) -> Job:
    return Job(job_id=42, title="v1", status=status)


# ── 재발행 — 열어 둘 뿐이다 ────────────────────────────────────────


def test_republishing_opens_a_new_attempt_on_the_completed_publishing_run() -> None:
    repo = _Repo(_job(), [_publishing(RunStatus.COMPLETED)])

    response = _client(repo).post("/jobs/42/publish")

    assert response.status_code == 202, response.text
    assert response.json() == {
        "job_id": 42,
        "run_id": PUBLISH,
        "attempt_seq": 2,
        "status": "REQUESTED",
    }
    assert [r.run_id for r in repo.republished] == [PUBLISH]
    assert repo.resumed == [42], "Job 을 다시 열지 않으면 끝나도 settle_job 이 닫을 것이 없다"
    assert repo.committed == 1


def test_republishing_refuses_a_job_that_is_not_done() -> None:
    for status in (JobStatus.DRAFT, JobStatus.RUNNING, JobStatus.FAILED):
        repo = _Repo(_job(status), [_publishing(RunStatus.COMPLETED)])
        response = _client(repo).post("/jobs/42/publish")
        assert response.status_code == 409, status
        assert repo.republished == [] and repo.committed == 0


def test_republishing_refuses_when_nothing_was_ever_published() -> None:
    assert _client(_Repo(_job(), [])).post("/jobs/42/publish").status_code == 409

    repo = _Repo(_job(), [_publishing(RunStatus.FAILED)])
    response = _client(repo).post("/jobs/42/publish")
    assert response.status_code == 409 and repo.republished == [], "실패한 발행을 «되돌린다»"


def test_republishing_refuses_while_an_attempt_is_open() -> None:
    repo = _Repo(_job(), [_publishing(RunStatus.COMPLETED)])
    repo.open_attempt = True

    response = _client(repo).post("/jobs/42/publish")

    assert response.status_code == 409
    assert repo.resumed == [] and repo.committed == 0


def test_republishing_an_unknown_job_is_404() -> None:
    assert _client(_Repo(None, [])).post("/jobs/42/publish").status_code == 404


# ── 버전 — 현재는 계산한다 ─────────────────────────────────────────


def _version(job_id, supersedes, published: datetime | None, destination="ftp.example:21"):
    return JobVersion(
        job_id=job_id,
        title=f"v{job_id}",
        status=JobStatus.DONE,
        supersedes_job_id=supersedes,
        created_at=T0 + timedelta(hours=job_id),
        published_at=published,
        destination=destination,
    )


def test_the_current_version_is_the_last_one_published_to_that_destination() -> None:
    versions = [
        _version(1, None, T0 + timedelta(days=1)),
        _version(2, 1, T0 + timedelta(days=2)),
        #: 3 은 2 를 대체했지만 아직 발행 전 — 현재는 여전히 2 다.
        _version(3, 2, None),
    ]
    repo = _Repo(Job(job_id=3, title="v3", status=JobStatus.DONE), [], versions)

    body = _client(repo).get("/jobs/3/versions").json()

    assert body["root_job_id"] == 1 and body["current_job_id"] == 2
    assert [(v["job_id"], v["is_current"]) for v in body["versions"]] == [
        (1, False),
        (2, True),
        (3, False),
    ]


def test_rolling_back_makes_the_old_version_current_again() -> None:
    """옛 Job 을 재발행하면 그 published_at 이 가장 늦어져 현재가 된다 — 포인터 없이."""
    versions = [
        _version(1, None, T0 + timedelta(days=3)),
        _version(2, 1, T0 + timedelta(days=2)),
    ]
    repo = _Repo(Job(job_id=1, title="v1", status=JobStatus.DONE), [], versions)

    body = _client(repo).get("/jobs/1/versions").json()

    assert body["current_job_id"] == 1


def test_versions_to_different_destinations_are_each_current() -> None:
    versions = [
        _version(1, None, T0 + timedelta(days=1), destination="a:21"),
        _version(2, 1, T0 + timedelta(days=2), destination="b:21"),
    ]
    repo = _Repo(Job(job_id=1, title="v1", status=JobStatus.DONE), [], versions)

    body = _client(repo).get("/jobs/1/versions").json()

    assert [v["is_current"] for v in body["versions"]] == [True, True]


def test_versions_of_an_unknown_job_is_404() -> None:
    assert _client(_Repo(None, [])).get("/jobs/42/versions").status_code == 404
