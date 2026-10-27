"""의미 분석은 Job 의 판(gov.json)이 그 run 폴더에 놓인 «뒤»에 나간다 (ddl/015).

    판 스냅샷 run 없음      → 연다 · 이번 건은 안 보낸다 (Transient)
    아직 열려 있음          → 안 보낸다 (Transient)
    COMPLETED              → 서버 쪽 복사 · 간선 · 보낸다
    FAILED                 → 판 없이 보낸다

그리고 의미 분석의 `documents` 에는 판 스냅샷에서 온 간선이 끼지 않는다.
실제 SQL 은 통합 테스트가 본다. 여기는 가짜 저장소로 판단만 본다.
"""

from __future__ import annotations

from typing import Any

import pytest
from ardp_handler.adapters.component import Transient
from ardp_handler.adapters.transitions import ModuleRef
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.state import Run, RunEdge, RunStatus, RunType

JOB = 24
SNAP_OUT = f"s3://ardp/job/{JOB}/7/snap/gov.json"

_CATALOG = {
    ("ardp-connector", "main"): ModuleRef(3, "main", 3, "ardp-connector"),
    ("ardp-extractor", "main"): ModuleRef(4, "main", 4, "ardp-extractor"),
    ("ardp-domain-context-semantic", "semantic_analysis"): ModuleRef(
        8, "semantic_analysis", 5, "ardp-domain-context-semantic"
    ),
    ("ardp-governance", "policy_snapshot"): ModuleRef(15, "policy_snapshot", 7, "ardp-governance"),
}


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        handler_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


def _run(run_id: str, component_nm: str, module_nm: str, **kw: Any) -> Run:
    module = _CATALOG[(component_nm, module_nm)]
    return Run(
        run_id=run_id,
        job_id=JOB,
        module_id=module.module_id,
        status=kw.pop("status", RunStatus.COMPLETED),
        run_type=RunType.ONE_FILE,
        input_uri=kw.pop("input_uri", f"s3://ardp/job/{JOB}/x/{run_id}"),
        output_uri=kw.pop("output_uri", f"s3://ardp/job/{JOB}/{module.component_id}/{run_id}/o"),
        component_id=module.component_id,
        component_nm=component_nm,
        module_nm=module_nm,
        **kw,
    )


SEM = _run("sem", "ardp-domain-context-semantic", "semantic_analysis", status=RunStatus.REQUESTED)


class Repo:
    def __init__(self, snapshot: Run | None) -> None:
        self.snapshot = snapshot
        self.opened: list[dict[str, Any]] = []
        self.linked: list[tuple[Run, list[Run]]] = []
        self.runs = {
            r.run_id: r
            for r in (
                _run("raw", "ardp-connector", "main"),
                _run("ext", "ardp-extractor", "main"),
                *([snapshot] if snapshot else []),
            )
        }

    def module(self, component_nm: str, module_nm: str) -> ModuleRef | None:
        return _CATALOG.get((component_nm, module_nm))

    def stage_runs(self, job_id: int, module_id: int) -> list[Run]:
        return [self.snapshot] if self.snapshot and module_id == 15 else []

    def open_run(self, **kwargs: Any) -> bool:
        self.opened.append(kwargs)
        return True

    def job(self, job_id: int) -> None:
        return None

    def run(self, run_id: str) -> Run | None:
        return None

    def link_inputs(self, child: Run, parents: list[Run]) -> int:
        self.linked.append((child, list(parents)))
        return len(parents)

    def run_edges(self, run_id: str) -> list[RunEdge]:
        edges = [RunEdge(JOB, "ext", 1, "sem", 1, f"s3://ardp/job/{JOB}/4/ext/document.json")]
        if self.snapshot:
            edges.append(RunEdge(JOB, "snap", 1, "sem", 1, SNAP_OUT))
        return edges

    def runs_by_ids(self, job_id: int, run_ids: list[str]) -> list[Run]:
        return [self.runs[r] for r in run_ids if r in self.runs]

    def roots_of(self, run_ids: list[str], *, root_module_id: int) -> dict[str, str]:
        assert root_module_id == 3, "뿌리는 수집 모듈로만 찾는다"
        assert "snap" not in run_ids, "판 스냅샷은 문서가 아니다"
        return {r: "raw" for r in run_ids}


class Store:
    def __init__(self, fail: bool = False) -> None:
        self.copied: list[tuple[str, str]] = []
        self.fail = fail

    def copy(self, source: str, target: str) -> None:
        if self.fail:
            raise OSError("S3 가 응답하지 않는다")
        self.copied.append((source, target))


def test_a_missing_snapshot_is_opened_and_the_run_waits() -> None:
    repo, store = Repo(snapshot=None), Store()

    with pytest.raises(Transient):
        external._deliver_policy(repo, store, _settings(), SEM)

    (opened,) = repo.opened
    assert opened["module_id"] == 15 and opened["input_uri"] == f"s3://ardp/job/{JOB}/"
    assert store.copied == []


def test_an_open_snapshot_holds_the_semantic_run() -> None:
    snapshot = _run("snap", "ardp-governance", "policy_snapshot", status=RunStatus.RUNNING)
    repo, store = Repo(snapshot), Store()

    with pytest.raises(Transient):
        external._deliver_policy(repo, store, _settings(), SEM)

    assert store.copied == [] and repo.linked == []


def test_a_completed_snapshot_is_copied_into_the_semantic_run_folder() -> None:
    snapshot = _run("snap", "ardp-governance", "policy_snapshot", output_uri=SNAP_OUT)
    repo, store = Repo(snapshot), Store()

    external._deliver_policy(repo, store, _settings(), SEM)

    assert store.copied == [(SNAP_OUT, f"s3://ardp/job/{JOB}/5/sem/gov.json")]
    ((child, parents),) = repo.linked
    assert child.run_id == "sem" and [p.run_id for p in parents] == ["snap"]


def test_a_failed_snapshot_lets_the_run_go_without_a_policy() -> None:
    snapshot = _run("snap", "ardp-governance", "policy_snapshot", status=RunStatus.FAILED)
    repo, store = Repo(snapshot), Store()

    external._deliver_policy(repo, store, _settings(), SEM)

    assert store.copied == [] and repo.linked == []


def test_a_copy_failure_is_transient() -> None:
    snapshot = _run("snap", "ardp-governance", "policy_snapshot", output_uri=SNAP_OUT)

    with pytest.raises(Transient):
        external._deliver_policy(Repo(snapshot), Store(fail=True), _settings(), SEM)


def test_documents_leave_out_the_snapshot_edge() -> None:
    snapshot = _run("snap", "ardp-governance", "policy_snapshot", output_uri=SNAP_OUT)

    documents = external._documents(Repo(snapshot), SEM)

    assert documents == [{"document_id": "raw", "uri": f"s3://ardp/job/{JOB}/4/ext/document.json"}]
