"""DCE 전송 URI만 변환하고 저장된 입력·문서 신원·콜백은 보존한다."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
from ardp_app_orchestrator import identity
from ardp_app_orchestrator.settings import OrchestratorSettings
from ardp_app_orchestrator.stages import external
from ardp_app_orchestrator.stages.table import PIPELINE
from ardp_app_orchestrator.state import Run, RunStatus


@pytest.mark.parametrize("stage", PIPELINE)
def test_sender_translates_only_dce_uris(monkeypatch, stage):
    run = Run(
        run_id="8ba298ae-bde5-5589-950a-675ae9943658",
        job_id=22,
        module_id=8,
        component_id=5,
        component_nm=stage.component_nm,
        module_nm=stage.module_nm,
        run_type=stage.run_type,
        status=RunStatus.REQUESTED,
        input_uri=(
            "s3://ardp/job/22/5/"
            if stage.module_nm == "relation_analysis"
            else "s3://ardp/job/22/4/upstream/data/extract/document.json"
        ),
    )
    parameters = {
        "domain_code": "test",
        "documents": [
            {"document_id": "root-1", "uri": "s3://ardp/job/22/4/a/document.json"},
            {"document_id": "root-2", "uri": "s3://ardp/job/22/4/b/"},
        ],
    }
    saved_run, saved_parameters = deepcopy(run), deepcopy(parameters)
    sent, marked, policy = [], [], []
    monkeypatch.setattr(external, "_parameters", lambda *_: parameters)
    monkeypatch.setattr(external, "_deliver_policy", lambda *_: policy.append(True))
    repo = SimpleNamespace(
        held_run_ids=lambda _: set(),
        mark_running=lambda run_id, **kw: marked.append((run_id, kw)),
    )
    client = SimpleNamespace(execute=lambda request, **kw: sent.append((request, kw)))
    settings = OrchestratorSettings(
        pg_dsn="postgresql://unused",
        orchestrator_callback_url="http://orchestrator-api:3071",
        callback_secret="test",
        s3_bucket="ardp",
        _env_file=None,
    )

    assert list(external._sender(repo, client, settings, stage, None)([run])) == [(run, None)]
    request, options = sent[0]
    expected_output = f"s3://ardp/job/22/5/{run.run_id}/"
    assert request.output_uri == expected_output
    assert request.input_uri == (
        expected_output if stage.module_nm == "semantic_analysis" else saved_run.input_uri
    )
    expected_parameters = deepcopy(saved_parameters)
    if stage.component == "dce":
        expected_parameters["documents"][0]["uri"] = "s3://ardp/job/22/4/a/"
    assert request.parameters == expected_parameters
    token = identity.callback_token(run.run_id, "test", run.attempt_seq)
    assert request.callback_url == (
        f"http://orchestrator-api:3071/callback/{run.run_id}?a={run.attempt_seq}&t={token}"
    )
    assert options == {"run": stage.module_nm}
    assert marked == [(run.run_id, {"attempt_seq": run.attempt_seq})]
    assert policy == ([True] if stage.needs_policy else [])
    assert run == saved_run
    assert parameters == saved_parameters
