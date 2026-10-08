"""Run ID 필터의 라우터 전달과 페이지 밖 건수 재조회 검증."""

from contextlib import contextmanager
from unittest.mock import Mock

from ardp_app_orchestrator.api import create_app
from ardp_app_orchestrator.settings import OrchestratorSettings
from fastapi.testclient import TestClient


def test_run_filter_is_preserved_when_count_is_reloaded() -> None:
    repo = Mock()
    repo.job.return_value = object()
    repo.failed_runs_of_job.side_effect = [([], 0), ([], 1)]

    @contextmanager
    def open_repo():
        yield repo

    settings = OrchestratorSettings(
        pg_dsn="postgresql://unused",
        orchestrator_callback_url="http://unused.test",
        callback_secret="test",
        _env_file=None,
    )
    client = TestClient(create_app(settings, repo_factory=open_repo))
    response = client.get(
        "/jobs/7/errors",
        params={"run_id": "target", "stage_id": "ingest", "file_name": "report", "page": 2},
    )
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 1
    assert [call.kwargs for call in repo.failed_runs_of_job.call_args_list] == [
        {"stages": ["ingest"], "file_name": "report", "run_id": "target", "page": 2, "size": 10},
        {"stages": ["ingest"], "file_name": "report", "run_id": "target", "page": 1, "size": 10},
    ]
