"""계보는 «행»이고, 콜백은 «자기 시도»만 옮긴다 (ddl/007)

두 가지를 DB 없이 확인한다. 실제 SQL 의 값은 `integration-tests/test_run_lineage.py` 가 본다.

  ① 다음 run 을 여는 자리가 간선을 쓴다 — `open_next` 가 `link_inputs` 를 부르고,
     `fail()` 이 새 시도로 간선을 복사한다. 「이 run 다음은?」이 추정이 아니라 행이 된다
  ② 콜백 URL 이 시도 번호를 나르고(`?a=`), 토큰이 그 시도에 묶인다. 시도 1 의 늦은
     콜백이 시도 2 를 닫지 못한다 — 첫 울타리는 토큰, 둘째는 `settle(attempt_seq=)`
"""

from __future__ import annotations

import ast
import inspect
import textwrap
from contextlib import contextmanager
from typing import Any

from ardp_handler import identity
from ardp_handler.adapters import transitions
from ardp_handler.adapters.protocol import ExecuteRequest
from ardp_handler.api import create_app
from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages import external
from ardp_handler.stages.table import stage_of
from ardp_handler.state import Job, JobStatus, Run, RunEdge, RunStatus, RunType
from fastapi.testclient import TestClient

SECRET = "s"
RUN = "8ba298ae-bde5-5589-950a-675ae9943658"
NEXT = "0d5f6a1e-1b2c-5d3e-8f4a-9b8c7d6e5f4a"


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://x:y@127.0.0.1:1/z",
        handler_callback_url="http://orchestrator.test:3071",
        callback_secret=SECRET,
        _env_file=None,
    )


def _code_of(fn) -> str:
    """docstring 을 뺀 «실행 코드»만. 설명만 있고 코드는 안 고친 상태가 초록이 되면 안 된다."""
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    node = tree.body[0]
    assert isinstance(node, ast.FunctionDef)
    if (
        node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
        and isinstance(node.body[0].value.value, str)
    ):
        node.body = node.body[1:]
    return ast.unparse(node)


# ── ① 간선은 다음 run 을 여는 트랜잭션에서 쓰인다 ─────────────────────


def test_linking_inputs_writes_edge_rows() -> None:
    sql = _code_of(transitions.Transitions.link_inputs)
    assert "INSERT INTO ardp.orc_run_edge" in sql, "간선을 안 쓴다 — 계보가 추정으로 돌아간다"
    assert "ON CONFLICT DO NOTHING" in sql, "형제 콜백이 같은 자식을 두 번 열면 간선이 두 벌이 된다"
    assert "RunStatus.COMPLETED" in sql, "실패한 부모를 입력 생산자로 적을 수 있다"


def test_a_retry_carries_its_input_edges_to_the_new_attempt() -> None:
    """재시도는 새 행이다. 같은 부모의 같은 산출물을 다시 먹으므로 간선도 따라간다."""
    sql = _code_of(transitions.Transitions.fail)
    assert "copy_input_edges" in sql, "새 시도 행에 입력 간선이 없다 — 재시도의 계보가 끊긴다"
    assert "retry_limit" in sql, "백필이 준 예산이 재시도 행으로 안 넘어간다"


def test_opening_the_next_run_links_it_to_its_parents() -> None:
    src = _code_of(external._open)
    assert "link_inputs" in src, "`_open` 이 간선을 안 쓴다 — 여는 자리와 적는 자리가 갈린다"
    barrier = _code_of(external._open_barrier)
    assert "completed_runs_in_stage" in barrier, (
        "배리어가 부모 «목록»을 안 모은다 — n:1 이 안 남는다"
    )
    assert "parents=parents" in barrier


def test_every_transition_is_fenced_by_the_attempt() -> None:
    """늦은 신호는 «자기 시도»만 건드린다. 네 전이 전부가 `attempt_seq` 조건을 갖는다."""
    for method in (
        transitions.Transitions.mark_running,
        transitions.Transitions.release,
        transitions.Transitions.fail,
        transitions.Transitions.settle,
    ):
        sql = _code_of(method)
        assert "attempt_seq = %(seq)s" in sql, f"{method.__name__} 이 시도 번호로 안 좁힌다"


# ── ② 콜백 URL 과 토큰이 시도에 묶인다 ──────────────────────────────


def test_the_token_is_bound_to_the_attempt() -> None:
    first = identity.callback_token(RUN, SECRET, 1)
    assert first != identity.callback_token(RUN, SECRET, 2), "시도 1 의 토큰으로 시도 2 를 연다"
    assert first != identity.callback_token(RUN, SECRET), "옛 모양(시도 없음)과 새 모양이 같다"
    assert first == identity.callback_token(RUN, SECRET, 1)


class _SendRepo:
    def __init__(self) -> None:
        self.running: list[tuple[str, int | None]] = []

    def job(self, job_id: int) -> Job:
        return Job(job_id=job_id, title="t", status=JobStatus.RUNNING, parameters={})

    def mark_running(self, run_id: str, *, attempt_seq: int | None = None) -> None:
        self.running.append((run_id, attempt_seq))

    #: 012 — 전송 직전 보류 확인. 이 검사에는 보류가 없다.
    def held_run_ids(self, runs) -> set[str]:
        return set()

    #: 019 — 전송 직전 상태 확인. 이 검사에는 검수 대기 · 패스가 없다.
    def not_requested(self, runs) -> set[str]:
        return set()


class _SendClient:
    def __init__(self) -> None:
        self.sent: list[ExecuteRequest] = []

    def execute(self, request: ExecuteRequest, *, run: str) -> None:
        self.sent.append(request)


def test_the_callback_url_carries_the_attempt_and_its_token() -> None:
    """`/callback/{run_id}?a={attempt_seq}&t={token}` — 컨테이너는 이 주소를 그대로 부른다."""
    repo, client = _SendRepo(), _SendClient()
    run = Run(
        run_id=RUN,
        job_id=42,
        module_id=4,
        status=RunStatus.REQUESTED,
        run_type=RunType.ONE_FILE,
        input_uri="s3://ardp/job/42/3/x/a.pdf",
        attempt_seq=2,
        component_id=3,
        component_nm="ardp-connector",
        module_nm="main",
    )
    #: 수집은 판도 앞 단계 문서도 읽지 않으므로 저장소를 쓰지 않는다.
    work = external._sender(repo, client, _settings(), stage_of("ardp-connector", "main"), None)

    outcomes = list(work([run]))

    assert outcomes == [(run, None)]
    (request,) = client.sent
    token = identity.callback_token(RUN, SECRET, 2)
    assert request.callback_url == f"http://orchestrator.test:3071/callback/{RUN}?a=2&t={token}"
    assert repo.running == [(RUN, 2)], "202 를 «그 시도»에 적지 않는다"


# ── ③ 콜백 표면 — 늦은 시도는 200 «already» 이고 아무것도 안 옮긴다 ──


class _CallbackRepo:
    """열린 시도가 2 인 run. 시도 1 의 콜백은 열린 시도가 아니다."""

    def __init__(self) -> None:
        self.settled: list[dict[str, Any]] = []
        self.closed = 0
        self.open_attempt = 2
        self.edges: list[RunEdge] = []
        self.status = RunStatus.RUNNING

    def run(self, run_id: str) -> Run | None:
        if run_id != RUN:
            return None
        return Run(
            run_id=RUN,
            job_id=42,
            module_id=4,
            status=self.status,
            run_type=RunType.ONE_FILE,
            input_uri="s3://ardp/job/42/3/x/a.pdf",
            attempt_seq=self.open_attempt,
            component_id=4,
            component_nm="ardp-extractor",
            module_nm="main",
        )

    def settle(self, run_id: str, *, attempt_seq: int | None = None, **kwargs: Any) -> tuple:
        self.settled.append({"run_id": run_id, "attempt_seq": attempt_seq, **kwargs})
        if attempt_seq is not None and attempt_seq != self.open_attempt:
            return "already", self.run(run_id)
        run = self.run(run_id)
        run.status = RunStatus.COMPLETED
        run.output_uri = kwargs.get("output_uri")
        return "completed", run

    #: 021 — 취소로 접은 시도의 늦은 콜백인가. 이 검사에는 취소가 없다.
    def late_callback_for_abort(self, run_id: str, attempt_seq: int | None) -> None:
        return None

    def run_edges(self, run_id: str) -> list[RunEdge]:
        return self.edges

    #: 이웃 run 객체 — 이 가짜는 run 하나만 안다. 나머지 이웃은 «모른다»고 답한다.
    def runs_by_ids(self, job_id: int, run_ids) -> list[Run]:
        return [self.run(i) for i in run_ids if i == RUN]

    #: 다음 단계에 이 Job 의 run 이 «있는가» — 간선 없는 자식(007 이전)을 가르는 재료.
    next_stage_runs: list[Run] = []

    def module(self, component_nm: str, module_nm: str):
        from ardp_handler.adapters.transitions import ModuleRef

        return ModuleRef(
            module_id=5, module_nm=module_nm, component_id=5, component_nm=component_nm
        )

    def stage_runs(self, job_id: int, module_id: int) -> list[Run]:
        return self.next_stage_runs

    def job(self, job_id: int) -> Job | None:
        return Job(job_id=42, title="t", status=JobStatus.RUNNING) if job_id == 42 else None

    def job_edges(self, job_id: int, *, limit: int) -> list[RunEdge]:
        return self.edges[:limit]

    def commit(self) -> None:
        pass


def _app(repo: _CallbackRepo, monkeypatch) -> TestClient:
    @contextmanager
    def open_repo():
        yield repo

    #: 성공 콜백의 뒤처리(다음 run · Job 종료)는 여기서 보는 것이 아니다.
    monkeypatch.setattr(
        external, "close_run", lambda *a, **k: setattr(repo, "closed", repo.closed + 1)
    )
    return TestClient(create_app(_settings(), repo_factory=open_repo))


def _body() -> dict:
    return {
        "status": "COMPLETED",
        "output_uri": f"s3://ardp/job/42/4/{RUN}/a.json",
        "component_version": "0.2.0",
    }


def test_a_late_callback_from_an_old_attempt_settles_nothing(monkeypatch) -> None:
    repo = _CallbackRepo()
    client = _app(repo, monkeypatch)
    token = identity.callback_token(RUN, SECRET, 1)

    response = client.post(f"/callback/{RUN}?a=1&t={token}", json=_body())

    assert response.status_code == 200, "4xx 를 주면 컨테이너가 무한히 두드린다"
    assert response.json()["outcome"] == "already"
    assert repo.settled and repo.settled[0]["attempt_seq"] == 1, "시도 번호를 정산에 안 넘긴다"
    assert repo.closed == 0, "늦은 콜백이 다음 단계를 열었다"


def test_a_token_of_another_attempt_is_refused(monkeypatch) -> None:
    """시도 2 의 토큰을 `a=1` 에 붙이면 404 — 토큰이 시도에 묶여 있다."""
    client = _app(_CallbackRepo(), monkeypatch)
    token = identity.callback_token(RUN, SECRET, 2)

    assert client.post(f"/callback/{RUN}?a=1&t={token}", json=_body()).status_code == 404


def test_the_current_attempt_still_settles_and_closes(monkeypatch) -> None:
    repo = _CallbackRepo()
    client = _app(repo, monkeypatch)
    token = identity.callback_token(RUN, SECRET, 2)

    response = client.post(f"/callback/{RUN}?a=2&t={token}", json=_body())

    assert response.json() == {"ok": True, "outcome": "completed"}
    assert repo.closed == 1


def test_a_legacy_url_without_an_attempt_is_still_accepted(monkeypatch) -> None:
    """롤링 전에 나간 요청의 콜백 — `?t=` 만 있다. 그 토큰은 시도 없이 계산한 것이다."""
    repo = _CallbackRepo()
    client = _app(repo, monkeypatch)
    token = identity.callback_token(RUN, SECRET)

    response = client.post(f"/callback/{RUN}?t={token}", json=_body())

    assert response.json()["outcome"] == "completed"
    assert repo.settled[0]["attempt_seq"] is None, "시도 없는 URL 에 시도를 지어냈다"


# ── ④ 계보 조회 — 「다음이 없다」도 답이다 ──────────────────────────


def _edge(parent: str, child: str) -> RunEdge:
    return RunEdge(
        job_id=42,
        parent_run_id=parent,
        parent_attempt_seq=1,
        child_run_id=child,
        child_attempt_seq=1,
        input_uri="s3://ardp/job/42/4/x/a.json",
    )


def test_lineage_says_created_when_a_child_exists(monkeypatch) -> None:
    repo = _CallbackRepo()
    #: 중간 단계 run — 부모(connector)와 자식(의미 분석) 양쪽이 기록돼 있어야 EXPLICIT 이다.
    repo.edges = [_edge("a" * 36, RUN), _edge(RUN, NEXT)]
    client = _app(repo, monkeypatch)

    body = client.get(f"/runs/{RUN}/lineage").json()

    assert body["downstream_run_ids"] == [NEXT]
    assert body["upstream_run_ids"] == ["a" * 36]
    assert body["next_stage"] == {
        "component_nm": "ardp-domain-context-semantic",
        "module_nm": "semantic_analysis",
    }
    assert body["next_runs_state"] == "CREATED"
    assert body["lineage_coverage"] == "EXPLICIT"


def test_lineage_says_not_created_while_the_barrier_waits(monkeypatch) -> None:
    """extractor 가 끝났는데 형제가 남아 배리어가 아직이다 — 「없다」가 아니라 「아직」."""
    repo = _CallbackRepo()
    client = _app(repo, monkeypatch)

    body = client.get(f"/runs/{RUN}/lineage").json()

    assert body["next_runs_state"] == "NOT_CREATED"
    assert body["next_stage"]["component_nm"] == "ardp-domain-context-semantic"
    #: 간선이 하나도 없는 중간 단계 run 은 007 이전의 것일 수 있다 — 추정하지 않는다.
    assert body["lineage_coverage"] == "UNRECORDED"


def test_a_child_made_before_007_is_reported_as_unrecorded_not_missing(monkeypatch) -> None:
    """다음 단계에 run 은 있는데 이 run 에서 나가는 간선이 없다 — 「없다」가 아니라 「모른다」."""
    repo = _CallbackRepo()
    repo.next_stage_runs = [repo.run(RUN)]
    repo.status = RunStatus.COMPLETED
    client = _app(repo, monkeypatch)

    body = client.get(f"/runs/{RUN}/lineage").json()

    assert body["next_runs_state"] == "UNRECORDED"
    assert body["downstream_run_ids"] == [], "간선 없는 자식을 추정해 답했다"
    assert body["lineage_coverage"] == "UNRECORDED"


def test_a_run_still_running_has_no_child_yet_even_if_siblings_do(monkeypatch) -> None:
    """형제가 먼저 끝나 다음 단계에 run 이 생겼어도, 안 끝난 이 run 의 자식은 아직 없다."""
    repo = _CallbackRepo()
    repo.next_stage_runs = [repo.run(RUN)]
    repo.status = RunStatus.RUNNING
    client = _app(repo, monkeypatch)

    body = client.get(f"/runs/{RUN}/lineage").json()

    assert body["next_runs_state"] == "NOT_CREATED"


def test_job_lineage_reports_truncation_instead_of_cutting_silently(monkeypatch) -> None:
    repo = _CallbackRepo()
    repo.edges = [_edge(RUN, NEXT), _edge(RUN, "b" * 36), _edge(RUN, "c" * 36)]
    client = _app(repo, monkeypatch)

    body = client.get("/jobs/42/lineage?limit=2").json()

    assert len(body["edges"]) == 2
    assert body["truncated"] is True
    assert client.get("/jobs/7/lineage").status_code == 404
