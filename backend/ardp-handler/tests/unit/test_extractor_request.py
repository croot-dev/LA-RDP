"""extractor(0.0.2~)는 input_uri로 수집 run의 출력 폴더를, 원본 파일은 documents로 받는다."""

from types import SimpleNamespace

from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.stages.table import PIPELINE
from ardp_handler.state import Job, JobStatus, Run, RunStatus


def test_extractor_request_names_the_run_folder_and_sends_the_source_file(monkeypatch):
    stage = next(stage for stage in PIPELINE if stage.component == "extractor")
    job = Job(job_id=44, title="pptx", status=JobStatus.RUNNING, parameters={"enrichment": True})
    source = "s3://ardp/job/44/3/d8e8c6d6-dfea-530c-bc68-6ed5084f3bbe/Introduction+of+XCAL-Mobile_KOR.pptx"
    run = Run(
        run_id="21cf2f26-6e34-5105-9ec9-51af54247dc0",
        job_id=job.job_id,
        module_id=2,
        component_id=4,
        component_nm=stage.component_nm,
        module_nm=stage.module_nm,
        run_type=stage.run_type,
        status=RunStatus.REQUESTED,
        input_uri=source,
    )
    repo = SimpleNamespace(
        job=lambda _: job,
        held_run_ids=lambda _: set(),
        not_requested=lambda _: set(),
        mark_running=lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        external,
        "_documents",
        lambda *args: [{"document_id": "d8e8c6d6-dfea-530c-bc68-6ed5084f3bbe", "uri": source}],
    )
    sent = []
    client = SimpleNamespace(execute=lambda request, **kwargs: sent.append(request.as_payload()))
    settings = OrchestratorSettings(
        pg_dsn="postgresql://unused",
        handler_callback_url="http://handler-api:3071",
        callback_secret="test",
        s3_bucket="ardp",
        _env_file=None,
    )

    assert list(external._sender(repo, client, settings, stage, None)([run])) == [(run, None)]
    #: 앞 단계(수집) run의 출력 폴더가 다음 단계의 입력이다.
    assert sent[0]["input_uri"] == "s3://ardp/job/44/3/d8e8c6d6-dfea-530c-bc68-6ed5084f3bbe/"
    assert sent[0]["output_uri"] == f"s3://ardp/job/44/4/{run.run_id}/"
    #: Job 의 `enrichment` 는 의미 분석 전용이라 추출 요청에서 제외 (`Stage.own_parameters`).
    assert sent[0]["parameters"] == {
        "documents": [{"document_id": "d8e8c6d6-dfea-530c-bc68-6ed5084f3bbe", "uri": source}],
    }
    #: DB 의 입력 주소(계보)는 원본 파일 그대로다.
    assert run.input_uri == source
