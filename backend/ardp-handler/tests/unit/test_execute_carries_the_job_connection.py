"""커넥터 단계의 요청은 `parameters.job_connection_id` 로 접속 정보 사본을 가리킨다 (CN-IF-002).

본문은 계약 §2.2 의 공통 4개 필드 그대로이고, 사본 참조는 `parameters` 안에 실린다.
그 값은 사용자가 아니라 등록이 정한 것이라 사용자 키와 겹치면 우리 값이 이긴다.
"""

from __future__ import annotations

import pytest
from ardp_handler.stages.external import _parameters
from ardp_handler.state import Job, JobStatus, Run, RunStatus, RunType


class JobRepo:
    def __init__(self, parameters: dict) -> None:
        self._job = Job(job_id=42, title="t", status=JobStatus.RUNNING, parameters=parameters)

    def job(self, job_id: int) -> Job | None:
        return self._job if job_id == 42 else None


def _run(*, module_nm: str, job_connection_id: int | None) -> Run:
    return Run(
        run_id="8ba298ae-bde5-5589-950a-675ae9943658",
        job_id=42,
        module_id=3,
        status=RunStatus.REQUESTED,
        run_type=RunType.ONE_FILE,
        input_uri="/upload/a.pdf",
        job_connection_id=job_connection_id,
        component_id=3,
        component_nm="ardp-connector",
        module_nm=module_nm,
    )


def test_a_connector_run_carries_its_job_connection_in_parameters() -> None:
    repo = JobRepo({"domain_code": "DOM-001"})

    parameters = _parameters(repo, _run(module_nm="main", job_connection_id=17))

    assert parameters == {"domain_code": "DOM-001", "job_connection_id": 17}


def test_the_registered_copy_wins_over_a_user_supplied_key() -> None:
    """사용자가 같은 키를 넣어도 등록이 정한 사본을 가리킨다. 접속 정보는 옵션이 아니다."""
    repo = JobRepo({"job_connection_id": 999})

    parameters = _parameters(repo, _run(module_nm="main", job_connection_id=17))

    assert parameters["job_connection_id"] == 17


def test_a_stage_without_a_connection_sends_the_user_parameters_untouched() -> None:
    """수집 다음부터는 원천이 우리 스토리지라 사본이 없다. 키 자체가 없어야 한다."""
    repo = JobRepo({"domain_code": "DOM-001"})
    run = _run(module_nm="bundling", job_connection_id=None)
    run.component_nm = "ardp-packager"

    assert _parameters(repo, run) == {"domain_code": "DOM-001"}


def test_the_job_parameters_object_is_not_mutated() -> None:
    """`job.parameters` 위에 얹되 원본은 그대로 둔다. 다음 run 이 같은 객체를 읽는다."""
    given = {"domain_code": "DOM-001"}
    repo = JobRepo(given)

    _parameters(repo, _run(module_nm="main", job_connection_id=17))

    assert given == {"domain_code": "DOM-001"}


def test_publishing_without_a_destination_is_refused_loudly() -> None:
    """목적지로 보내는 단계(packager/publishing)는 목적지 사본이 있어야 한다 (`OR-203`)."""
    repo = JobRepo({})
    run = _run(module_nm="publishing", job_connection_id=None)
    run.component_nm = "ardp-packager"

    with pytest.raises(ValueError, match="목적지"):
        _parameters(repo, run)


THRESHOLDS = {"green_min": 0.85, "yellow_min": 0.5}


def test_thresholds_go_to_the_extractor(monkeypatch: pytest.MonkeyPatch) -> None:
    """`thresholds` 는 추출 전용 옵션이다 (`Stage.own_parameters`). 값은 손대지 않는다."""
    #: `documents` 는 간선에서 만든다. 여기서 보는 것은 사용자 옵션뿐.
    monkeypatch.setattr("ardp_handler.stages.external._documents", lambda repo, run: [])
    repo = JobRepo({"domain_code": "DOM-001", "thresholds": THRESHOLDS})
    run = _run(module_nm="main", job_connection_id=None)
    run.component_nm = "ardp-extractor"

    parameters = _parameters(repo, run)

    assert parameters["thresholds"] == THRESHOLDS
    assert parameters["domain_code"] == "DOM-001"


@pytest.mark.parametrize(
    ("component_nm", "module_nm", "job_connection_id"),
    [
        ("ardp-connector", "main", 17),
        ("ardp-packager", "bundling", None),
        ("ardp-governance", "policy_snapshot", None),
    ],
)
def test_thresholds_stay_out_of_every_other_stage(
    component_nm: str, module_nm: str, job_connection_id: int | None
) -> None:
    """추출 전용 키는 다른 단계의 요청에서 빠진다. 나머지 옵션은 그대로 간다."""
    repo = JobRepo({"domain_code": "DOM-001", "thresholds": THRESHOLDS})
    run = _run(module_nm=module_nm, job_connection_id=job_connection_id)
    run.component_nm = component_nm

    parameters = _parameters(repo, run)

    assert "thresholds" not in parameters
    assert parameters["domain_code"] == "DOM-001"


ANALYSIS_OPTIONS = {
    "domain_code": "DOM-001",
    "thresholds": THRESHOLDS,
    "domain_expert": True,
    "governance": False,
    "enrichment": True,
    "generate_candidates": False,
    "analyze_relations": True,
}


@pytest.mark.parametrize(
    ("component_nm", "module_nm", "owned"),
    [
        ("ardp-extractor", "main", {"thresholds"}),
        (
            "ardp-domain-context-semantic",
            "semantic_analysis",
            {"domain_expert", "governance", "enrichment", "generate_candidates"},
        ),
        ("ardp-domain-context-relation", "relation_analysis", {"analyze_relations"}),
        ("ardp-packager", "bundling", set()),
    ],
)
def test_each_analysis_option_goes_only_to_its_stage(
    monkeypatch: pytest.MonkeyPatch, component_nm: str, module_nm: str, owned: set[str]
) -> None:
    """분석 옵션은 해석하는 단계의 요청에만 실린다. 소유 단계가 없는 키는 전 단계 공통."""
    monkeypatch.setattr("ardp_handler.stages.external._documents", lambda repo, run: [])
    repo = JobRepo(ANALYSIS_OPTIONS)
    run = _run(module_nm=module_nm, job_connection_id=None)
    run.component_nm = component_nm

    parameters = _parameters(repo, run)
    parameters.pop("documents", None)

    assert set(parameters) == owned | {"domain_code"}
    assert all(parameters[key] == ANALYSIS_OPTIONS[key] for key in parameters)
