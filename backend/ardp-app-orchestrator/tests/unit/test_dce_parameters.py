"""DCE 실행 옵션은 요청 그대로 전달한다. 유효값 계산과 manifest 기록은 DCE의 책임."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages import external
from ardp_app_orchestrator.stages.table import PIPELINE
from ardp_app_orchestrator.state import Job, JobStatus, Run, RunStatus


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"enrichment": True, "domain_expert": False, "governance": False},
        {"enrichment": False, "domain_expert": True, "governance": True},
        {"domain_expert": True, "governance": False, "enrichment": False},
    ],
)
def test_semantic_request_preserves_requested_options(monkeypatch, options):
    saved = deepcopy(options)
    stage = next(stage for stage in PIPELINE if stage.module_nm == "semantic_analysis")
    job = Job(job_id=22, title="enrichment", status=JobStatus.RUNNING, parameters=options)
    run = Run(
        run_id="8ba298ae-bde5-5589-950a-675ae9943658",
        job_id=job.job_id,
        module_id=8,
        component_id=5,
        component_nm=stage.component_nm,
        module_nm=stage.module_nm,
        run_type=stage.run_type,
        status=RunStatus.REQUESTED,
        input_uri="s3://ardp/job/22/4/upstream/document.json",
    )
    repo = SimpleNamespace(
        job=lambda _: job,
        held_run_ids=lambda _: set(),
        mark_running=lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(external, "_deliver_policy", lambda *args: None)
    monkeypatch.setattr(
        external,
        "_documents",
        lambda *args: [{"document_id": "root-1", "uri": run.input_uri}],
    )
    sent = []
    client = SimpleNamespace(execute=lambda request, **kwargs: sent.append(request.as_payload()))
    settings = OrchestratorSettings(
        pg_dsn="postgresql://unused",
        orchestrator_callback_url="http://orchestrator-api:3071",
        callback_secret="test",
        s3_bucket="ardp",
        _env_file=None,
    )

    assert list(external._sender(repo, client, settings, stage, None)([run])) == [(run, None)]
    assert sent[0]["parameters"] == {
        **saved,
        "documents": [{"document_id": "root-1", "uri": "s3://ardp/job/22/4/upstream/"}],
    }
    assert job.parameters == saved
