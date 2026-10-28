"""배리어는 마지막으로 끝난 run 이 실패여도 열린다.

재현된 결함: run 이 `FAILED` 로 확정되는 세 경로(콜백 · 타임아웃 회수 · 제출 중
영구 실패)가 `settle_job` 만 부르고 배리어를 시도하지 않았다. 실패는 재시도로
늦게 끝나므로 실패가 섞인 Job 은 거의 항상 실패가 마지막이고, 그러면

    semantic_analysis 5건 중 4건 COMPLETED · 1건 FAILED(마지막)
    → relation_analysis run 이 생기지 않은 채 Job 이 DONE

이제 terminal 이 되는 모든 경로가 `external.close_run` 하나를 지난다. 이 파일은
그 함수를 가짜 저장소로 확인한다. 실제 SQL(잠금 · 집계)은 통합 테스트가 본다.
"""

from __future__ import annotations

from typing import Any

from ardp_handler.adapters.transitions import ModuleRef
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.state import JobStatus, Run, RunStatus, RunType

JOB = 42

#: 카탈로그 흉내. `(component_nm, module_nm)` → module_id.
_CATALOG = {
    ("ardp-connector", "main"): (3, 3),
    ("ardp-extractor", "main"): (4, 4),
    ("ardp-domain-context-semantic", "semantic_analysis"): (5, 5),
    ("ardp-domain-context-relation", "relation_analysis"): (6, 6),
    ("ardp-packager", "bundling"): (7, 8),
    ("ardp-packager", "publishing"): (8, 8),
    ("ardp-governance", "proposal_import"): (9, 9),
}


def _proposals(status: RunStatus, status_msg: str | None = '{"created": 0}') -> Run:
    """Job 의 제안 가져오기 run — 관계 분석 배리어가 이것을 먼저 본다 (GV-IF-002)."""
    return Run(
        run_id="018f-proposals",
        job_id=JOB,
        module_id=9,
        status=status,
        run_type=RunType.N_FILE,
        input_uri=f"s3://ardp/job/{JOB}/5/",
        status_msg=status_msg,
        component_id=9,
        component_nm="ardp-governance",
        module_nm="proposal_import",
    )


_NOTHING_NEW = _proposals(RunStatus.COMPLETED)


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        handler_callback_url="http://orchestrator.test:3071",
        callback_secret="s",
        _env_file=None,
    )


class BarrierRepo:
    """배리어 판정에 필요한 것만 흉내. 집계 값은 테스트가 정한다.

    - `open_left` 는 배리어 바로 앞 단계(semantic_analysis)의 열린 run 수
    - `upstream_left` 는 그보다 앞 단계의 열린 run 수 — 보류 · 대기 중인 수집
    """

    def __init__(
        self,
        *,
        open_left: int,
        completed: int,
        upstream_left: int = 0,
        proposals: Run | None = _NOTHING_NEW,
    ) -> None:
        #: 기본은 «가져오기가 끝났고 새 후보는 없다» — 배리어 판정만 보는 검사는 관문을 지나친다.
        #: `None` 은 가져오기 run 이 아직 없는 Job 이다.
        self.proposals = proposals
        self.open_left = open_left
        self.upstream_left = upstream_left
        self.completed = completed
        self.job_status = JobStatus.RUNNING
        self.job_status_msg: str | None = None
        self.locked: list[tuple[int, int]] = []
        self.opened: list[dict[str, Any]] = []
        self.linked: list[tuple[str, list[str]]] = []
        self.settle_calls = 0

    def module(self, component_nm: str, module_nm: str) -> ModuleRef | None:
        found = _CATALOG.get((component_nm, module_nm))
        if found is None:
            return None
        module_id, component_id = found
        return ModuleRef(
            module_id=module_id,
            module_nm=module_nm,
            component_id=component_id,
            component_nm=component_nm,
        )

    def lock_stage(self, job_id: int, module_id: int) -> None:
        self.locked.append((job_id, module_id))

    def open_in_modules(self, job_id: int, module_ids: list[int]) -> int:
        """배리어보다 앞선 단계 전부의 열린 run 수. connector 가 들어 있어야 상류가 보인다."""
        seen = self.open_left
        if 3 in module_ids:  # ardp-connector/main
            seen += self.upstream_left
        return seen

    def completed_runs_in_stage(self, job_id: int, module_id: int) -> list[Run]:
        """성공한 형제들 — 배리어가 여는 자식의 부모. 수만 맞으면 된다."""
        component_nm, module_nm = (
            ("ardp-domain-context-semantic", "semantic_analysis")
            if module_id == 5
            else ("ardp-extractor", "main")
        )
        return [
            Run(
                run_id=f"018f-parent-{i}",
                job_id=job_id,
                module_id=module_id,
                status=RunStatus.COMPLETED,
                run_type=RunType.ONE_FILE,
                input_uri=f"s3://ardp/job/{job_id}/x/{i}.pdf",
                output_uri=f"s3://ardp/job/{job_id}/{module_id}/018f-parent-{i}/{i}.json",
                component_id=module_id,
                component_nm=component_nm,
                module_nm=module_nm,
            )
            for i in range(self.completed)
        ]

    def stage_runs(self, job_id: int, module_id: int) -> list[Run]:
        """제안 가져오기 run 만 흉내 — 관문(`_review_gate`)이 묻는 것이다."""
        assert module_id == 9
        return [self.proposals] if self.proposals is not None else []

    def destination_of(self, job_id: int) -> None:
        return None

    def open_run(self, **kwargs: Any) -> bool:
        self.opened.append(kwargs)
        self.open_left += 1
        return True

    def job(self, job_id: int) -> None:
        """범위 재수행 · standby 가 없는 Job — 019 의 갈래를 타지 않는다."""
        return None

    def run(self, run_id: str) -> Run | None:
        """이 검사에서 연 자식 — 간선의 자식 쪽. 열기 «전»에는 없다(`None`)."""
        found = [o for o in self.opened if o["run_id"] == run_id]
        if not found:
            return None
        opened = found[-1]
        return Run(
            run_id=run_id,
            job_id=opened["job_id"],
            module_id=opened["module_id"],
            status=opened["status"],
            run_type=opened["run_type"],
            input_uri=opened["input_uri"],
        )

    def link_inputs(self, child: Run, parents: list[Run]) -> int:
        """계보 간선 — 자식이 먹은 부모들. 부모는 성공한 시도여야 한다."""
        assert all(p.status is RunStatus.COMPLETED and p.output_uri for p in parents)
        self.linked.append((child.run_id, [p.run_id for p in parents]))
        return len(parents)

    def abort_job(self, job_id: int, reason: str) -> bool:
        if self.job_status is not JobStatus.RUNNING:
            return False
        self.job_status = JobStatus.FAILED
        self.job_status_msg = reason
        return True

    def settle_job(self, job_id: int) -> bool:
        self.settle_calls += 1
        if self.job_status is not JobStatus.RUNNING or self.open_left + self.upstream_left > 0:
            return False
        self.job_status = JobStatus.DONE
        return True


def _run(
    component_nm: str, module_nm: str, *, status: RunStatus, output_uri: str | None = None
) -> Run:
    module_id, component_id = _CATALOG[(component_nm, module_nm)]
    return Run(
        run_id="018f-run",
        job_id=JOB,
        module_id=module_id,
        status=status,
        run_type=RunType.ONE_FILE,
        input_uri=f"s3://ardp/job/{JOB}/{component_id}/x/a.pdf",
        output_uri=output_uri,
        component_id=component_id,
        component_nm=component_nm,
        module_nm=module_nm,
    )


# ── 실패가 마지막일 때 ────────────────────────────────────────────────


def test_a_failed_last_semantic_run_opens_relation_when_siblings_succeeded() -> None:
    """의미 분석 4건 성공, 마지막 1건 실패여도 관계 추출 배리어가 열린다."""
    repo = BarrierRepo(open_left=0, completed=4)
    run = _run("ardp-domain-context-semantic", "semantic_analysis", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.locked == [(JOB, 5)], "판정 전에 의미 분석 단계를 잠가야 한다"
    (opened,) = repo.opened
    assert opened["module_id"] == 6
    assert opened["run_type"] == RunType.N_FILE
    #: 관계 분석은 의미 분석 컴포넌트(5)의 프리픽스를 받는다. 무엇을 읽을지는 `documents` 다.
    assert opened["input_uri"] == f"s3://ardp/job/{JOB}/5/"
    assert repo.settle_calls == 1
    assert repo.job_status is JobStatus.RUNNING, "다음 단계 run 이 열렸으니 Job 은 아직이다"
    #: 계보 — 배리어의 자식은 성공한 형제 «넷»을 부모로 갖는다. 실패한 하나는 없다.
    ((_child, parents),) = repo.linked
    assert len(parents) == 4, "n:1 간선이 성공한 부모 수만큼 안 놓였다"


def test_a_failed_run_with_siblings_still_open_does_nothing() -> None:
    """아직 열린 형제가 있다. 마지막으로 끝나는 run 이 이 자리를 맡는다."""
    repo = BarrierRepo(open_left=2, completed=1)
    run = _run("ardp-extractor", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.opened == []
    assert repo.job_status is JobStatus.RUNNING
    assert repo.settle_calls == 1, "부르되 조건부 UPDATE 가 0행이어야 한다"


def test_a_stage_where_everything_failed_closes_the_job_with_a_reason() -> None:
    """성공이 0건이면 빈 프리픽스로 다음 단계를 열지 않는다. 조용히 DONE 도 아니다."""
    repo = BarrierRepo(open_left=0, completed=0)
    run = _run("ardp-extractor", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.opened == []
    assert repo.job_status is JobStatus.FAILED
    assert repo.job_status_msg and "전부 실패" in repo.job_status_msg


def test_a_failed_collect_run_with_extraction_still_open_does_nothing() -> None:
    """수집 run 이 실패했다. 다음 1-file 단계는 열 것이 없고, 추출이 아직 돌고 있으니
    그 뒤 배리어도 기다린다. 마지막으로 끝나는 추출 run 이 이 자리를 맡는다."""
    repo = BarrierRepo(open_left=2, completed=1)
    run = _run("ardp-connector", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.locked == [(JOB, 5)], "판정은 배리어 앞 단계(semantic_analysis) 열쇠로 잠근다"
    assert repo.opened == []
    assert repo.job_status is JobStatus.RUNNING
    assert repo.settle_calls == 1


# ── 상류가 아직 열려 있을 때 (Job 137) ───────────────────────────────


def test_the_barrier_waits_while_collection_is_still_held() -> None:
    """Job 137 — 수집 1,107건이 보류 중인데 추출 737건이 전부 실패했다.

    추출 단계만 보면 「다 끝났고 전부 실패」라 Job 이 FAILED 로 닫혔다. 보류된 수집 run 은
    아직 추출 run 조차 없으므로 판정에서 빠져 있었다. 상류가 열려 있으면 기다린다.
    """
    repo = BarrierRepo(open_left=0, completed=0, upstream_left=1107)
    run = _run("ardp-extractor", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.opened == []
    assert repo.job_status is JobStatus.RUNNING, "보류된 수집이 남았는데 Job 을 닫았다"
    assert repo.job_status_msg is None


def test_the_barrier_does_not_open_with_a_partial_set_while_collection_runs() -> None:
    """수집이 남아 있으면 완료된 의미 분석 일부만으로 관계 추출을 열지 않는다."""
    repo = BarrierRepo(open_left=0, completed=3, upstream_left=5)
    run = _run(
        "ardp-domain-context-semantic",
        "semantic_analysis",
        status=RunStatus.COMPLETED,
        output_uri=f"s3://ardp/job/{JOB}/5/x/a.json",
    )

    external.close_run(repo, _settings(), run, completed=True)

    assert repo.opened == [], "수집이 끝나기 전에 일부 결과만으로 관계 추출을 열었다"
    assert repo.job_status is JobStatus.RUNNING


def test_a_failed_last_collect_run_opens_relation_for_what_succeeded() -> None:
    """수집 실패가 마지막이어도 이미 성공한 의미 분석 결과로 관계 추출을 연다."""
    repo = BarrierRepo(open_left=0, completed=3)
    run = _run("ardp-connector", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    (opened,) = repo.opened
    assert opened["module_id"] == 6
    ((_child, parents),) = repo.linked
    assert len(parents) == 3
    assert repo.job_status is JobStatus.RUNNING


def test_a_job_where_every_collect_run_failed_closes_with_a_reason() -> None:
    """수집이 전부 실패해 추출 run 이 하나도 없다. 전에는 조용히 DONE 이었다."""
    repo = BarrierRepo(open_left=0, completed=0)
    run = _run("ardp-connector", "main", status=RunStatus.FAILED)

    external.close_run(repo, _settings(), run, completed=False)

    assert repo.opened == []
    assert repo.job_status is JobStatus.FAILED
    assert repo.job_status_msg and "전부 실패" in repo.job_status_msg


# ── 성공은 전과 같다 ──────────────────────────────────────────────────


def test_a_completed_run_still_opens_the_next_one_file_stage() -> None:
    repo = BarrierRepo(open_left=0, completed=1)
    run = _run(
        "ardp-connector",
        "main",
        status=RunStatus.COMPLETED,
        output_uri=f"s3://ardp/job/{JOB}/3/x/a.pdf",
    )

    external.close_run(repo, _settings(), run, completed=True)

    (opened,) = repo.opened
    assert opened["module_id"] == 4
    assert opened["input_uri"] == f"s3://ardp/job/{JOB}/3/x/a.pdf"
    assert repo.settle_calls == 1
    #: 계보 — 1:1 이라도 간선은 행이다. 부모는 방금 끝난 그 run 하나.
    assert repo.linked == [(opened["run_id"], ["018f-run"])]


def test_a_completed_last_semantic_run_opens_relation_barrier() -> None:
    repo = BarrierRepo(open_left=0, completed=5)
    run = _run(
        "ardp-domain-context-semantic",
        "semantic_analysis",
        status=RunStatus.COMPLETED,
        output_uri=f"s3://ardp/job/{JOB}/5/x/a.json",
    )

    external.close_run(repo, _settings(), run, completed=True)

    (opened,) = repo.opened
    assert opened["module_id"] == 6
    assert repo.job_status is JobStatus.RUNNING


# ── 제안 가져오기 관문 (GV-IF-002) ───────────────────────────────────


def _last_semantic() -> Run:
    return _run(
        "ardp-domain-context-semantic",
        "semantic_analysis",
        status=RunStatus.COMPLETED,
        output_uri=f"s3://ardp/job/{JOB}/5/x/a.json",
    )


def test_relation_waits_for_the_proposals_to_be_imported_first() -> None:
    """의미 분석이 다 끝나면 관계 분석이 아니라 제안 가져오기를 먼저 연다."""
    repo = BarrierRepo(open_left=0, completed=3, proposals=None)

    external.close_run(repo, _settings(), _last_semantic(), completed=True)

    (opened,) = repo.opened
    assert opened["module_id"] == 9, "관계 분석보다 가져오기가 먼저다"
    assert opened["input_uri"] == f"s3://ardp/job/{JOB}/5/", "의미 분석 컴포넌트의 프리픽스"
    ((_child, parents),) = repo.linked
    assert len(parents) == 3, "읽을 문서 = 성공한 의미 분석 run 들"


def test_relation_does_not_open_while_the_import_runs() -> None:
    repo = BarrierRepo(open_left=0, completed=3, proposals=_proposals(RunStatus.RUNNING))

    external.close_run(repo, _settings(), _last_semantic(), completed=True)

    assert repo.opened == []


def test_new_candidates_put_relation_on_review() -> None:
    """새로 만든 후보가 있으면 관계 분석은 검수 대기(STANDBY)로 열린다 — 승인해야 간다."""
    proposals = _proposals(RunStatus.COMPLETED, '{"created": 4, "skipped": 1}')
    repo = BarrierRepo(open_left=0, completed=3, proposals=proposals)

    external.close_run(repo, _settings(), proposals, completed=True)

    (opened,) = repo.opened
    assert opened["module_id"] == 6 and opened["status"] is RunStatus.STANDBY


def test_no_new_candidates_send_relation_straight_to_the_queue() -> None:
    proposals = _proposals(RunStatus.COMPLETED, '{"created": 0, "skipped": 7}')
    repo = BarrierRepo(open_left=0, completed=3, proposals=proposals)

    external.close_run(repo, _settings(), proposals, completed=True)

    (opened,) = repo.opened
    assert opened["module_id"] == 6 and opened["status"] is RunStatus.REQUESTED


def test_a_failed_or_unreadable_import_puts_relation_on_review() -> None:
    """무엇이 들어갔는지 모르면 사람이 본다 — 실패든, 합계를 못 읽었든."""
    for proposals in (_proposals(RunStatus.FAILED), _proposals(RunStatus.COMPLETED, "ok")):
        repo = BarrierRepo(open_left=0, completed=3, proposals=proposals)

        external.close_run(
            repo, _settings(), proposals, completed=proposals.status is RunStatus.COMPLETED
        )

        (opened,) = repo.opened
        assert opened["module_id"] == 6 and opened["status"] is RunStatus.STANDBY
