"""`ardp-app-orchestrator` 계약 — 오케스트레이터가 «듣는» 문

`contracts/interface.md` §2.1 · §2.2 · §3 이 정본. 이 파일은 그것을 파이썬으로 옮긴 것.
어긋나면 문서가 옳다.

    OR-IF-001  POST /callback/{run_id}?t=…
    OR-IF-002  GET  /health
    OR-IF-003  POST /jobs
    OR-IF-004  POST /jobs/{job_id}/start
    OR-IF-005  GET  /jobs/{job_id} · GET /jobs/{job_id}/runs
    OR-IF-006  GET  /runs/{run_id}

── DB 없이 검사하는 이유 ───────────────────────────────────────────
- 여기서 확인하는 것은 **「어떤 요청에 어떤 코드로 답하는가」**이지 SQL 이 아님
- 그 답이 컨테이너의 재시도 여부를 정함 — 이미 끝난 run 에 4xx 를 주면 무한히 두드림
- 그래서 Postgres 없이도 늘 돌아야 함

실제 전이(조건부 UPDATE 가 두 번째 콜백에 0행을 내는가)는 `tests/contract/` 몫.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime

import pytest
from ardp.app.orchestrator import identity, uri
from ardp.app.orchestrator.adapters.transitions import ModuleRef
from ardp.app.orchestrator.api import create_app
from ardp.app.orchestrator.settings import OrchestratorSettings
from ardp.app.orchestrator.state import (
    Job,
    JobStatus,
    Run,
    RunStatus,
    RunType,
)
from fastapi.testclient import TestClient

FILER = "http://seaweedfs:8888/buckets"
SECRET = "test-secret"
JOB = 12

#: 카탈로그 — `(component_nm, module_nm)` → `module_id` · `component_id`.
#: 진짜는 `ardp.component_module` 이 말하고, 여기는 그 «모양»만 흉내.
CATALOG: dict[tuple[str, str], ModuleRef] = {
    ("ardp-connector", "main"): ModuleRef(1, "main", 3, "ardp-connector"),
    ("ardp-extractor", "main"): ModuleRef(2, "main", 5, "ardp-extractor"),
    ("ardp-domain-agent", "main"): ModuleRef(3, "main", 6, "ardp-domain-agent"),
    ("ardp-packager", "main"): ModuleRef(4, "main", 7, "ardp-packager"),
    ("ardp-connector", "deliver"): ModuleRef(5, "deliver", 3, "ardp-connector"),
}

EXTRACTOR = CATALOG[("ardp-extractor", "main")]
INPUT = f"s3://ardp/job/{JOB}/3/018f-prev/result.json"
RUN_ID = identity.run_id(JOB, EXTRACTOR.module_id, INPUT)
TOKEN = identity.callback_token(RUN_ID, SECRET)
#: 우리가 «주는» 자리 — 저장하지 않고 계산한다 (`/{job_id}/{component_id}/{run_id}/`).
PREFIX = f"s3://ardp/job/{JOB}/{EXTRACTOR.component_id}/{RUN_ID}/"


class FakeRepo:
    """`Transitions` 의 «규약»만 흉내. SQL 은 계약 테스트가 봄."""

    def __init__(self, run: Run | None, *, job: Job | None = None) -> None:
        self._run = run
        self._job = job or Job(
            job_id=JOB,
            title="8월 배포",
            status=JobStatus.RUNNING,
            parameters={"destination_connection_id": 7},
        )
        self.settles: list[dict] = []
        self.opened: list[dict] = []
        self.settled_jobs: list[int] = []
        self.aborted: list[tuple[int, str]] = []
        self.created: list[dict] = []
        self.started: list[int] = []
        self.versions: list[tuple[int, str]] = []
        self.committed = 0
        #: `n-file` 배리어 판정. 0 이면 「앞단계가 전부 끝났다」.
        self.open_in_job = 0
        self.locked: list[tuple[int, int]] = []

    # ── 카탈로그 ─────────────────────────────────────────────────────

    def module(self, component_nm: str, module_nm: str) -> ModuleRef | None:
        return CATALOG.get((component_nm, module_nm))

    def note_component_version(self, component_id: int, version: str | None) -> None:
        if version:
            self.versions.append((component_id, version))

    # ── run ──────────────────────────────────────────────────────────

    def run(self, run_id: str) -> Run | None:
        return self._run if self._run and self._run.run_id == run_id else None

    def settle(self, run_id: str, **kwargs):
        self.settles.append({"run_id": run_id, **kwargs})
        assert self._run is not None
        if not self._run.is_open:
            #: 조건부 UPDATE 가 0행인 자리. **에러가 아님.**
            return "already", self._run
        if kwargs["completed"]:
            self._run.status = RunStatus.COMPLETED
            self._run.output_uri = kwargs.get("output_uri")
            self._run.status_msg = kwargs.get("status_msg")
            return "completed", self._run
        self._run.status = RunStatus.FAILED
        self._run.status_msg = kwargs.get("status_msg")
        return "failed", self._run

    def attempts(self, run_id: str) -> list[Run]:
        assert self._run is not None
        first = Run(
            run_id=run_id,
            job_id=JOB,
            module_id=self._run.module_id,
            status=RunStatus.FAILED,
            run_type=self._run.run_type,
            input_uri=self._run.input_uri,
            status_msg="연결이 끊겼다 — 읽는 중 EOF",
            attempt_seq=1,
            component_id=self._run.component_id,
            component_nm=self._run.component_nm,
            module_nm=self._run.module_nm,
            completed_at=datetime(2026, 8, 26, 9, 5),
        )
        return [first, self._run]

    def lock_stage(self, job_id: int, module_id: int) -> None:
        #: 배리어 판정을 직렬화. 여기서는 부르는지만 보고, 실제 잠금은 계약 테스트가 봄.
        self.locked.append((job_id, module_id))

    def open_in_stage(self, job_id: int, module_id: int) -> int:
        assert self.locked, "잠그기 «전»에 셌다 — 남의 미커밋 전이를 못 본다 (OR-204)"
        return self.open_in_job

    def open_run(self, *, run_id: str, status: RunStatus = RunStatus.REQUESTED, **kwargs) -> bool:
        if any(o["run_id"] == run_id for o in self.opened):
            return False  # PK — 같은 run 은 두 번 안 생긴다
        self.opened.append({"run_id": run_id, "status": status, **kwargs})
        return True

    def runs_of_job(self, job_id: int, *, component_nm=None, status=None, limit=500):
        return [self._run] if self._run else []

    def stage_counts(self, job_id: int):
        return {("ardp-connector", "main"): {"COMPLETED": 3}}

    def stage_output(self, job_id: int, module_id: int) -> str | None:
        #: deliver 모듈의 «실제로 쓴» 자리 — delivered_uri 의 재료.
        if module_id == CATALOG[("ardp-connector", "deliver")].module_id:
            return f"s3://ardp/job/{job_id}/3/018f-deliver/receipt.json"
        return None

    # ── job ──────────────────────────────────────────────────────────

    def job(self, job_id: int) -> Job | None:
        return self._job if self._job and self._job.job_id == job_id else None

    def create_job(self, *, title: str, parameters: dict | None) -> int:
        self.created.append({"title": title, "parameters": parameters})
        return 1001

    def start_job(self, job_id: int) -> bool:
        started = self._job is not None and self._job.status is JobStatus.DRAFT
        if started:
            self._job.status = JobStatus.RUNNING
            self.started.append(job_id)
        return started

    def settle_job(self, job_id: int) -> bool:
        self.settled_jobs.append(job_id)
        return True

    def abort_job(self, job_id: int, reason: str) -> bool:
        self.aborted.append((job_id, reason))
        return True

    def commit(self) -> None:
        self.committed += 1


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://unused",
        orchestrator_callback_url="http://localhost:3071",
        callback_secret=SECRET,
        s3_filer_url=FILER,
    )


def _client(run: Run | None, *, job: Job | None = None) -> tuple[TestClient, FakeRepo]:
    repo = FakeRepo(run, job=job)

    @contextmanager
    def factory():
        yield repo

    return TestClient(create_app(_settings(), repo_factory=factory)), repo


def _run(
    status: RunStatus = RunStatus.RUNNING,
    *,
    module: ModuleRef = EXTRACTOR,
    input_uri: str = INPUT,
    run_type: str = RunType.ONE_FILE,
    run_id: str | None = None,
) -> Run:
    rid = run_id or identity.run_id(JOB, module.module_id, input_uri)
    return Run(
        run_id=rid,
        job_id=JOB,
        module_id=module.module_id,
        status=status,
        run_type=run_type,
        input_uri=input_uri,
        attempt_seq=2,
        component_id=module.component_id,
        component_nm=module.component_nm,
        module_nm=module.module_nm,
        requested_at=datetime(2026, 8, 25, 9, 0),
    )


def _body(**over) -> dict:
    return {
        "status": "COMPLETED",
        "status_msg": "model=PP-OCRv5-ko",
        "output_uri": f"{FILER}/ardp/job/{JOB}/{EXTRACTOR.component_id}/{RUN_ID}/document.json",
        "component_version": "0.1.0",
        **over,
    }


def _post(client: TestClient, run_id: str = RUN_ID, token: str | None = None, **body):
    """콜백 1건. 토큰은 기본으로 «맞는» 것을 실음."""
    tok = identity.callback_token(run_id, SECRET) if token is None else token
    return client.post(f"/callback/{run_id}?t={tok}", json=_body(**body))


# ── 관리 ID — run_id 는 «계산»된다 ──────────────────────────────────


def test_the_run_id_is_always_the_same_for_the_same_three() -> None:
    """같은 `(job_id, module_id, input_uri)` → 언제나 같은 `run_id`.

    재료 셋이 전부 run 을 만들기 «전»에 정해져 있다 — 그래서 뽑지 않고 계산한다.
    """
    assert identity.run_id(JOB, 2, INPUT) == RUN_ID
    assert identity.run_id(JOB, 2, "nas://a/other.pdf") != RUN_ID


def test_the_output_place_is_the_same_on_every_retry() -> None:
    """산출물 자리가 `run_id` 로 계산됨 → 재시도마다 같은 자리.

    「같은 자리에 두 번 써도 안전하다」를 지탱하는 것이 이 결정론 하나다.
    """
    place = uri.run_prefix("ardp", JOB, EXTRACTOR.component_id, RUN_ID)
    assert place == PREFIX
    assert place.endswith("/"), "프리픽스가 아니다 — 산출물이 여러 장인 컴포넌트가 있다"


def test_the_prefix_path_is_the_three_ids() -> None:
    """경로가 곧 관리 ID — `/{job_id}/{component_id}/{run_id}/` (interface.md §1)."""
    assert f"/job/{JOB}/{EXTRACTOR.component_id}/{RUN_ID}/" in PREFIX


# ── OR-IF-002 · GET /health ─────────────────────────────────────────


def test_or_if_002_health_speaks_only_for_itself() -> None:
    """자기 자신만 말함 — 뒤쪽 컴포넌트의 건강을 모아 보여주지 않음."""
    client, _ = _client(None)
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["component"] == "ardp-app-orchestrator"
    assert body["component_version"]
    assert "components" not in body, "남의 건강을 모아 보여주고 있다"


# ── OR-IF-001 · 콜백 — 신원 ─────────────────────────────────────────


def test_or_if_001_a_callback_without_a_token_is_refused() -> None:
    client, repo = _client(_run())
    response = client.post(f"/callback/{RUN_ID}", json=_body())

    assert response.status_code == 404
    assert not repo.settles, "토큰 없이 전이가 일어났다"


def test_or_if_001_a_wrong_token_and_an_unknown_run_answer_identically() -> None:
    """「없다」와 「틀렸다」를 구분해 주지 않음 — 구분하면 존재 여부가 샘."""
    client, _ = _client(_run())
    wrong = client.post(f"/callback/{RUN_ID}?t=deadbeef", json=_body())

    other, _ = _client(None)
    unknown = other.post(f"/callback/{RUN_ID}?t=deadbeef", json=_body())

    assert wrong.status_code == unknown.status_code == 404
    assert wrong.content == unknown.content, "「없다」와 「틀렸다」가 구분된다"


def test_or_if_001_the_token_comparison_is_constant_time() -> None:
    """`secrets.compare_digest` — 앞자리부터 맞혀 보는 것을 막음."""
    import inspect

    from ardp.app.orchestrator import api

    source = inspect.getsource(api.create_app)
    assert "secrets.compare_digest" in source, "타이밍 비교로 토큰을 검사하고 있다"


def test_or_if_001_the_token_is_computed_not_stored() -> None:
    """토큰은 저장하지 않는다 — 검증할 때 다시 계산한다 (schema 규칙 ②).

    컬럼이 없으므로 유출될 자리도 없다. 비밀값이 비면 토큰을 «만들지 않음».
    """
    with pytest.raises(ValueError, match="ARDP_CALLBACK_SECRET"):
        identity.callback_token(RUN_ID, "")

    from ardp.app.orchestrator.adapters.transitions import RUN_FIELDS

    assert "callback_token" not in RUN_FIELDS, "토큰 컬럼이 돌아왔다 — 계산하는 값이다"


def test_or_if_001_the_callback_url_carries_the_token() -> None:
    """컨테이너에 넘기는 주소가 `?t=` 를 담고 있음 — 경로는 계약대로 그대로.

        http://…:3071/callback/{run_id}?t={token}
    """
    import httpx

    from ardp.app.orchestrator.adapters.component import ComponentClient
    from ardp.app.orchestrator.stages import external
    from ardp.app.orchestrator.stages.table import stage_of

    seen: list[dict] = []

    def capture(request: httpx.Request) -> httpx.Response:
        import json

        seen.append(json.loads(request.content))
        return httpx.Response(202, json={"accepted": True})

    repo = FakeRepo(None)
    repo.mark_running = lambda run_id: None  # type: ignore[attr-defined]
    client = ComponentClient("http://fake", transport=httpx.MockTransport(capture))
    work = external._sender(repo, client, _settings(), stage_of("ardp-extractor", "main"))
    list(work([_run(RunStatus.REQUESTED)]))

    assert seen, "컨테이너로 아무것도 안 나갔다"
    assert seen[0]["callback_url"] == f"http://localhost:3071/callback/{RUN_ID}?t={TOKEN}"
    #: 입력·산출물 주소는 HTTP 다 — 컨테이너에 `s3://` 를 주지 않는다.
    assert seen[0]["input_uri"].startswith(FILER)
    assert seen[0]["output_uri"].startswith(FILER)
    assert seen[0]["output_uri"].endswith("/"), "output_uri 는 프리픽스다"


def test_or_if_001_the_path_has_no_token_segment() -> None:
    """토큰은 쿼리(`?t=`)로만 — 경로 세그먼트가 아님 (§2.2 의 콜백 URL 예시)."""
    client, _ = _client(_run())
    response = client.post(f"/callback/{RUN_ID}/{TOKEN}", json=_body())
    assert response.status_code in (404, 405), "경로에 토큰 세그먼트가 열려 있다"


# ── OR-IF-001 · 콜백 — 전이 ─────────────────────────────────────────


def test_or_if_001_a_successful_callback_completes_the_run() -> None:
    client, repo = _client(_run())
    response = _post(client)

    assert response.status_code == 200
    assert response.json() == {"ok": True, "outcome": "completed"}
    settled = repo.settles[0]
    assert settled["completed"] is True
    #: HTTP 주소를 접어 `s3://` 로 저장 — 계보에 호스트가 박히면 안 된다.
    assert settled["output_uri"] == PREFIX + "document.json"
    assert settled["status_msg"] == "model=PP-OCRv5-ko"
    assert settled["component_version"] == "0.1.0"


def test_or_if_001_a_status_outside_the_vocabulary_is_refused() -> None:
    """계약의 어휘는 `COMPLETED | FAILED` 둘이다. 다른 값은 재시도해도 같으므로 4xx."""
    client, repo = _client(_run())
    response = _post(client, status="DONE")

    assert response.status_code == 422
    assert not repo.settles, "모르는 status 로 전이가 일어났다"


def test_or_if_001_completing_opens_the_next_stage_in_the_same_transaction() -> None:
    """extractor 가 끝나면 다음 단계(domain-agent, n-file 배리어) run 이 생김.

    커밋은 «하나» — 전이와 다음 run 생성이 같은 트랜잭션이어야 함.
    """
    client, repo = _client(_run())
    repo.open_in_job = 0  # 형제가 전부 끝났다 — 배리어가 열린다

    _post(client)

    assert len(repo.opened) == 1
    opened = repo.opened[0]
    assert opened["module_id"] == CATALOG[("ardp-domain-agent", "main")].module_id
    assert opened["run_type"] == RunType.N_FILE
    #: `n-file` 의 입력은 개별 파일이 아니라 Job 프리픽스.
    assert opened["input_uri"] == f"s3://ardp/job/{JOB}/"
    assert repo.committed == 1, "전이와 다음 run 생성이 다른 트랜잭션이다"


def test_or_if_001_a_barrier_waits_for_the_last_sibling() -> None:
    """형제가 남아 있으면 배리어가 안 열림 — 마지막 콜백이 그 자리를 맡음."""
    client, repo = _client(_run())
    repo.open_in_job = 2  # 아직 형제 둘이 처리 중

    response = _post(client)

    assert response.status_code == 200
    assert not repo.opened, "형제가 남았는데 배리어를 열었다"
    assert repo.locked, "배리어 판정 전에 단계를 안 잠갔다 (OR-204)"


def test_or_if_001_the_barrier_opens_exactly_one_run_for_the_job() -> None:
    """배리어 run 은 Job 당 1건 — `run_id` 가 (job, module, job프리픽스) 로 계산되므로.

    두 콜백이 동시에 열어도 두 번째 INSERT 는 0행 (PK).
    """
    client, repo = _client(_run())
    repo.open_in_job = 0

    _post(client)
    repo._run.status = RunStatus.RUNNING  # 같은 run 의 콜백이 또 온다 (재시도)
    _post(client)

    assert len(repo.opened) == 1, "배리어 run 이 두 건 생겼다"


def test_or_if_001_the_last_stage_closes_the_job() -> None:
    """deliver(마지막 단계)가 끝나면 다음 run 이 없고 Job 이 닫힘 (`OR-101` ①)."""
    deliver = CATALOG[("ardp-connector", "deliver")]
    bundle = f"s3://ardp/job/{JOB}/bundle.tar.gz"
    run = _run(module=deliver, input_uri=bundle, run_type=RunType.N_FILE)
    client, repo = _client(run)

    response = client.post(
        f"/callback/{run.run_id}?t={identity.callback_token(run.run_id, SECRET)}",
        json=_body(
            output_uri=(
                f"{FILER}/ardp/job/{JOB}/{deliver.component_id}/{run.run_id}/receipt.json"
            )
        ),
    )

    assert response.status_code == 200
    assert not repo.opened, "마지막 단계 다음에 run 을 또 만들었다"
    assert repo.settled_jobs == [JOB], "파이프라인 끝인데 Job 이 안 닫혔다"


def test_or_if_001_deliver_shows_where_the_pack_landed() -> None:
    """「팩이 어디로 갔나」 = deliver run 의 `output_uri`. `job` 에 복사하지 않음.

    화면은 `GET /jobs/{id}` 의 `delivered_uri` 로 본다 — 그 값은 «질의»다.
    """
    client, _ = _client(None)
    body = client.get(f"/jobs/{JOB}").json()
    assert body["delivered_uri"] == f"s3://ardp/job/{JOB}/3/018f-deliver/receipt.json"


def test_or_if_001_a_repeated_callback_does_not_transition_twice() -> None:
    """이미 끝난 run 의 콜백은 «200» — 에러를 내면 컨테이너가 무한 재시도."""
    client, repo = _client(_run(RunStatus.COMPLETED))
    response = _post(client)

    assert response.status_code == 200
    assert response.json()["outcome"] == "already"
    assert not repo.opened, "두 번째 콜백이 다음 단계를 또 열었다"


def test_or_if_001_an_unknown_run_is_refused() -> None:
    client, _ = _client(None)
    assert _post(client).status_code == 404


def test_or_if_001_an_output_outside_our_prefix_is_refused() -> None:
    """산출물 위치는 «우리가» 정해 줬다. 딴 데 쓰고 알려 오면 422 — 자격증명을
    안 넘기는 대신 이 검사가 있다."""
    client, repo = _client(_run())
    response = _post(
        client, output_uri=f"{FILER}/ardp/job/{JOB}/{EXTRACTOR.component_id}/elsewhere/a.json"
    )

    assert response.status_code == 422
    assert not repo.settles, "자리 밖 산출물로 전이가 일어났다"


def test_or_if_001_an_address_from_another_store_is_refused() -> None:
    """우리 스토리지 뿌리 밖의 주소 — 접을 수 없으므로 422."""
    client, _ = _client(_run())
    response = _post(client, output_uri="http://evil.example.com/a.json")
    assert response.status_code == 422


def test_or_if_001_a_success_without_an_address_is_refused() -> None:
    client, _ = _client(_run())
    response = _post(client, output_uri=None)
    assert response.status_code == 422


def test_or_if_001_a_failure_callback_is_accepted_and_counted() -> None:
    """실패 콜백도 200 — 실패는 «정상적인 결과 보고»다. `status_msg` 가 사유."""
    client, repo = _client(_run())
    response = _post(client, status="FAILED", status_msg="OCR 엔진이 3페이지에서 죽었다", output_uri=None)

    assert response.status_code == 200
    assert response.json()["outcome"] == "failed"
    settled = repo.settles[0]
    assert settled["completed"] is False
    assert settled["status_msg"] == "OCR 엔진이 3페이지에서 죽었다"
    #: 확정이면 닫히고, 한계 안이면 새 시도 행이 열려 있어 0행 — 어느 쪽이든 안전.
    assert repo.settled_jobs == [JOB]


def test_or_if_001_a_status_msg_that_is_not_text_does_not_break_us() -> None:
    """`status_msg` 의 모양을 계약이 안 정했다 — 객체가 와도 422 를 내지 않음."""
    client, repo = _client(_run())
    response = _post(client, status_msg={"pages": 237, "done": 200})

    assert response.status_code == 200
    assert repo.settles, "status_msg 타입 때문에 콜백을 거절했다"


def test_or_if_001_unknown_fields_pass_through_instead_of_breaking_us() -> None:
    """컨테이너가 필드를 늘렸다고 우리가 죽지 않음 (`extra="allow"`)."""
    client, _ = _client(_run())
    response = _post(client, model_version="PP-OCRv5-ko", queue_depth=3)
    assert response.status_code == 200


def test_or_if_001_the_component_version_reaches_the_catalog() -> None:
    """콜백의 `component_version` 이 카탈로그(`ardp.component.version`)를 갱신.

    버전의 자리는 거기 하나다 — run 마다 복사하지 않는다.
    """
    client, repo = _client(_run())
    _post(client)
    assert repo.settles[0]["component_version"] == "0.1.0"


def test_or_if_001_deliver_without_a_destination_stops_loudly() -> None:
    """packager 가 끝났는데 목적지 connection 이 없으면 — 조용히 건너뛰지 않고
    Job 을 닫고 사유를 남김 (`OR-203`)."""
    packager = CATALOG[("ardp-packager", "main")]
    run = _run(
        module=packager, input_uri=f"s3://ardp/job/{JOB}/", run_type=RunType.N_FILE
    )
    job = Job(job_id=JOB, title="목적지 없는 Job", status=JobStatus.RUNNING, parameters={})
    client, repo = _client(run, job=job)
    repo.open_in_job = 0

    response = client.post(
        f"/callback/{run.run_id}?t={identity.callback_token(run.run_id, SECRET)}",
        json=_body(
            output_uri=(
                f"{FILER}/ardp/job/{JOB}/{packager.component_id}/{run.run_id}/bundle.tar.gz"
            )
        ),
    )

    assert response.status_code == 200
    assert not repo.opened, "목적지가 없는데 deliver run 을 열었다"
    assert repo.aborted and "목적지" in repo.aborted[0][1], "사유 없이 멈췄다 (OR-203)"


# ── OR-IF-003 · POST /jobs ──────────────────────────────────────────


def test_or_if_003_a_job_is_created_as_a_draft() -> None:
    """Job 은 `DRAFT` 로 만들어짐 — 자동으로 돌지 않음. 시작은 별도 호출."""
    client, repo = _client(None)
    response = client.post(
        "/jobs",
        json={
            "title": "9월 정기 배포",
            "parameters": {"destination_connection_id": 7, "domain_code": "insurance"},
            "files": [{"source_uri": "nas://nas-archive/2026_09_약관.pdf"}],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "DRAFT"
    assert body["job_id"] == 1001
    assert body["file_count"] == 1
    #: `parameters` 는 해석하지 않고 보관 — 컴포넌트로 그대로 넘어간다.
    assert repo.created[0]["parameters"]["domain_code"] == "insurance"


def test_or_if_003_the_targets_become_registered_runs() -> None:
    """대상 목록 = 1단계 run 의 `REGISTERED` 행. **별도 원장 테이블이 없다.**

    `run_id` 는 (job, 1단계 모듈, source_uri) 로 «계산»된다 — 순번이 아니라
    주소가 신원이라, 목록이 바뀌어도 같은 파일은 같은 run 이다.
    """
    client, repo = _client(None)
    client.post(
        "/jobs",
        json={
            "title": "9월",
            "files": [
                {"source_uri": "nas://a/x.pdf"},
                {"source_uri": "nas://a/y.pdf"},
            ],
        },
    )

    connector = CATALOG[("ardp-connector", "main")]
    assert len(repo.opened) == 2
    assert all(o["status"] is RunStatus.REGISTERED for o in repo.opened), (
        "생성만 했는데 대기열(REQUESTED)에 들어갔다 — DRAFT 인 Job 이 밤사이 돈다"
    )
    assert repo.opened[0]["run_id"] == identity.run_id(1001, connector.module_id, "nas://a/x.pdf")


def test_or_if_003_duplicate_targets_fold_into_one_run() -> None:
    """같은 주소가 두 번 오면 run 은 1건 — 신원이 결정론이라 PK 가 접는다."""
    client, repo = _client(None)
    client.post(
        "/jobs",
        json={
            "title": "9월",
            "files": [{"source_uri": "nas://a/x.pdf"}, {"source_uri": "nas://a/x.pdf"}],
        },
    )
    assert len(repo.opened) == 1


# ── OR-IF-004 · POST /jobs/{job_id}/start ───────────────────────────


def test_or_if_004_starting_moves_a_draft_to_running() -> None:
    job = Job(job_id=JOB, title="초안", status=JobStatus.DRAFT)
    client, repo = _client(None, job=job)
    response = client.post(f"/jobs/{JOB}/start")

    assert response.status_code == 200
    assert response.json()["status"] == "RUNNING"
    assert repo.started == [JOB]


def test_or_if_004_starting_twice_is_refused_with_the_current_state() -> None:
    """두 번째 「시작」은 409 + 지금 상태 — 조용히 성공한 척하지 않음."""
    job = Job(job_id=JOB, title="이미 도는 중", status=JobStatus.RUNNING)
    client, _ = _client(None, job=job)
    response = client.post(f"/jobs/{JOB}/start")

    assert response.status_code == 409
    assert "RUNNING" in response.json()["error"]


def test_or_if_004_an_unknown_job_is_refused() -> None:
    client, _ = _client(None, job=Job(job_id=99, title="딴 것", status=JobStatus.DRAFT))
    assert client.post(f"/jobs/{JOB}/start").status_code == 404


# ── OR-IF-005 · GET /jobs/{job_id} ──────────────────────────────────


def test_or_if_005_a_new_job_already_shows_five_stages() -> None:
    """run 이 없어도 5단계가 전부 나옴 — 「아직 안 왔다」와 「없다」는 다른 사건."""
    client, _ = _client(None)
    body = client.get(f"/jobs/{JOB}").json()

    assert len(body["pipeline"]) == 5
    #: 행이 있는 단계만 상태가 있고, 나머지는 PENDING.
    assert body["pipeline"][0]["status"] == "COMPLETED"
    assert all(row["status"] == "PENDING" for row in body["pipeline"][1:])


def test_or_if_005_the_progress_is_a_query_not_a_column() -> None:
    """`file_count` 가 1단계 run 을 «센» 값 — 저장하지 않는다."""
    client, _ = _client(None)
    body = client.get(f"/jobs/{JOB}").json()
    assert body["file_count"] == 3  # stage_counts 의 COMPLETED 3


def test_or_if_005_the_connector_appears_twice_with_different_modules() -> None:
    """`ardp-connector` 가 1번(main)·5번(deliver)에 두 번 — 단계 신원은
    `(component_nm, module_nm)` 짝이다."""
    client, _ = _client(None)
    rows = client.get(f"/jobs/{JOB}").json()["pipeline"]

    connector = [r for r in rows if r["component_nm"] == "ardp-connector"]
    assert len(connector) == 2
    assert {r["module_nm"] for r in connector} == {"main", "deliver"}


def test_or_if_005_the_run_list_is_readable() -> None:
    client, _ = _client(_run())
    body = client.get(f"/jobs/{JOB}/runs").json()

    assert body["runs"][0]["run_id"] == RUN_ID
    assert body["runs"][0]["component_nm"] == "ardp-extractor"
    assert body["runs"][0]["attempt_seq"] == 2


def test_or_if_005_an_unknown_job_is_refused() -> None:
    client, _ = _client(None, job=Job(job_id=99, title="딴 것", status=JobStatus.DRAFT))
    assert client.get(f"/jobs/{JOB}").status_code == 404


# ── OR-IF-006 · GET /runs/{run_id} ──────────────────────────────────


def test_or_if_006_a_run_carries_its_attempts() -> None:
    """시도 이력이 그대로 나옴 — **행이 곧 계보다.** 사유가 시도마다 남는다."""
    client, _ = _client(_run())
    body = client.get(f"/runs/{RUN_ID}").json()

    assert [a["attempt_seq"] for a in body["attempts"]] == [1, 2]
    assert body["attempts"][0]["status"] == "FAILED"
    assert "EOF" in body["attempts"][0]["status_msg"], "1차 실패의 사유가 뭉개졌다"


def test_or_if_006_the_run_never_leaks_its_token() -> None:
    """응답 어디에도 토큰이 없음 — 애초에 저장돼 있지도 않다."""
    client, _ = _client(_run())
    text = client.get(f"/runs/{RUN_ID}").text

    assert TOKEN not in text
    assert "token" not in text.lower()


def test_or_if_006_an_unknown_run_is_refused() -> None:
    client, _ = _client(None)
    assert client.get(f"/runs/{RUN_ID}").status_code == 404


# ── 미구현 — 지우지 않고 «선언» ─────────────────────────────────────


@pytest.mark.xfail(
    strict=True,
    reason="OR-IF-001 미구현 — 콜백에 traceparent 를 실어 오면 그것으로 트레이스를 잇는다. "
    "관측 배선이 아직 없다",
)
def test_or_if_001_the_callback_joins_the_trace_it_was_started_from() -> None:
    client, _ = _client(_run())
    response = client.post(
        f"/callback/{RUN_ID}?t={TOKEN}",
        json=_body(),
        headers={"traceparent": "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"},
    )
    assert response.json()["trace_id"] == "0af7651916cd43dd8448eb211c80319c"
