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
from ardp.app.orchestrator import identity
from ardp.app.orchestrator.api import create_app
from ardp.app.orchestrator.settings import OrchestratorSettings
from ardp.app.orchestrator.state import (
    EventStatus,
    Job,
    JobStatus,
    PipelineRun,
    RunEvent,
    RunStatus,
    RunTarget,
    RunType,
)
from fastapi.testclient import TestClient

FILER = "http://seaweedfs:8888/buckets"
SECRET = "test-secret"
JOB = 12
COMPONENT = "ardp-extractor"
RUN = "main"
RUN_ID = identity.run_id(JOB, COMPONENT, RUN, 3)
TOKEN = identity.callback_token(RUN_ID, SECRET)
PREFIX = f"s3://ardp/job/{JOB}/{COMPONENT}/{RUN_ID}/"


class FakeRepo:
    """`Transitions` 의 «규약»만 흉내. SQL 은 계약 테스트가 봄."""

    def __init__(self, run: PipelineRun | None, *, job: Job | None = None) -> None:
        self._run = run
        self._job = job or Job(
            job_id=JOB,
            title="8월 배포",
            status=JobStatus.RUNNING,
            file_count=3,
            destination_connection_id=7,
        )
        self.calls: list[dict] = []
        self.opened: list[tuple[str, str, str]] = []
        self.settled_jobs: list[int] = []
        self.aborted: list[tuple[int, str]] = []
        self.delivered: list[tuple[int, str]] = []
        self.created: list[dict] = []
        self.started: list[int] = []
        self.committed = 0
        #: `n-file` 배리어 판정. 0 이면 「앞단계가 전부 끝났다」.
        self.open_in_job = 0
        self.locked: list[tuple[int, str, str]] = []

    # ── run ──────────────────────────────────────────────────────────

    def run(self, run_id: str) -> PipelineRun | None:
        return self._run if self._run and self._run.run_id == run_id else None

    def settle(self, run_id: str, **kwargs):
        self.calls.append({"run_id": run_id, **kwargs})
        assert self._run is not None
        if not self._run.is_open:
            #: 조건부 UPDATE 가 0행인 자리. **에러가 아님.**
            return "already", self._run
        return ("completed" if kwargs["success"] else "failed"), self._run

    def targets(self, run_id: str):
        return [RunTarget(run_id=run_id, ordinal=0, job_file_id=7, source_uri="s3://x/a.pdf")]

    def completed_targets(self, job_id: int, component_id: str, run: str):
        return [RunTarget(run_id="", ordinal=0, job_file_id=7, source_uri="s3://x/a.pdf")]

    def lock_stage(self, job_id: int, component_id: str, run: str) -> None:
        #: 배리어 판정을 직렬화. 여기서는 부르는지만 보고, 실제 잠금은 계약 테스트가 봄.
        self.locked.append((job_id, component_id, run))

    def open_count_in_job(self, job_id: int, component_id: str, run: str) -> int:
        assert self.locked, "잠그기 «전»에 셌다 — 남의 미커밋 전이를 못 본다 (OR-204)"
        return self.open_in_job

    def open_run(self, *, run_id: str, component_id: str, run: str, **kwargs) -> bool:
        self.opened.append((run_id, component_id, run))
        return True

    def events(self, run_id: str):
        return [
            RunEvent(run_id=run_id, status=EventStatus.STARTED, attempt=1),
            RunEvent(
                run_id=run_id,
                status=EventStatus.SUCCEEDED,
                attempt=1,
                component_version="0.1.0",
                occurred_at=datetime(2026, 8, 26, 9, 5),
            ),
        ]

    def runs_of_job(self, job_id: int, *, component_id=None, status=None, limit=500):
        return [self._run] if self._run else []

    def stage_counts(self, job_id: int):
        return {("ardp-connector", "main"): {"COMPLETED": 3}}

    # ── job ──────────────────────────────────────────────────────────

    def job(self, job_id: int) -> Job | None:
        return self._job if self._job and self._job.job_id == job_id else None

    def create_job(self, *, title: str, destination_connection_id, domain_code, files) -> int:
        self.created.append({"title": title, "files": len(files), "domain_code": domain_code})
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

    def set_delivered(self, job_id: int, delivered_uri: str) -> None:
        self.delivered.append((job_id, delivered_uri))

    def commit(self) -> None:
        self.committed += 1


def _settings() -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://unused",
        orchestrator_callback_url="http://localhost:3071",
        callback_secret=SECRET,
        s3_filer_url=FILER,
    )


def _client(run: PipelineRun | None, *, job: Job | None = None) -> tuple[TestClient, FakeRepo]:
    repo = FakeRepo(run, job=job)

    @contextmanager
    def factory():
        yield repo

    return TestClient(create_app(_settings(), repo_factory=factory)), repo


def _run(
    status: RunStatus = RunStatus.RUNNING,
    *,
    component_id: str = COMPONENT,
    run: str = RUN,
    run_id: str | None = None,
) -> PipelineRun:
    rid = run_id or RUN_ID
    return PipelineRun(
        run_id=rid,
        job_id=JOB,
        component_id=component_id,
        run=run,
        status=status,
        run_type=RunType.ONE_FILE,
        sequence_no=2,
        ordinal=3,
        callback_token=identity.callback_token(rid, SECRET),
        input_uri=f"s3://ardp/job/{JOB}/ardp-connector/abc/a.pdf",
        output_uri=f"s3://ardp/job/{JOB}/{component_id}/{rid}/",
        attempt=1,
        requested_at=datetime(2026, 8, 25, 9, 0),
    )


def _body(**over) -> dict:
    return {
        "success": True,
        "output_uri": f"{FILER}/ardp/job/{JOB}/{COMPONENT}/{RUN_ID}/document.json",
        "component_version": "0.1.0",
        **over,
    }


def _post(client: TestClient, run_id: str = RUN_ID, token: str | None = None, **body):
    """콜백 1건. 토큰은 기본으로 «맞는» 것을 실음."""
    tok = TOKEN if token is None else token
    return client.post(f"/callback/{run_id}?t={tok}", json=_body(**body))


# ── 관리 ID 3개, run_id 는 «계산»된다 ───────────────────────────────


def test_the_run_id_is_always_the_same_for_the_same_four() -> None:
    """같은 `(job_id, component_id, run, ordinal)` → 언제나 같은 `run_id`.

    깨지면 재시도마다 산출물 위치가 달라지고, 「같은 `output_uri` 에 두 번 써도
    안전」(§2.2)이 무너짐 — 스윕이 재제출할 때마다 고아 산출물 누적.
    """
    first = identity.run_id(12, COMPONENT, "main", 3)

    assert first == identity.run_id(12, COMPONENT, "main", 3)
    #: 넷 중 «어느 하나»만 달라도 다른 run.
    assert first != identity.run_id(13, COMPONENT, "main", 3)
    assert first != identity.run_id(12, "ardp-connector", "main", 3)
    assert first != identity.run_id(12, COMPONENT, "parse", 3)
    assert first != identity.run_id(12, COMPONENT, "main", 4)


def test_the_component_id_is_the_component_name() -> None:
    """`component_id` 값은 축약 코드가 아니라 **컴포넌트 이름** (interface.md §1).

    경로(`/{job_id}/{component_id}/{run_id}/`)에 그대로 들어가므로,
    `EXTR` 같은 코드를 쓰면 산출물 자리를 보고 어느 컴포넌트인지 알 수 없음.
    """
    from ardp.app.orchestrator.stages.table import COMPONENT_IDS, PIPELINE

    assert PIPELINE, "파이프라인 표가 비었다"
    for stage in PIPELINE:
        assert stage.component_id.startswith("ardp-"), (
            f"{stage.sequence_no}번의 component_id 가 컴포넌트 이름이 아니다: {stage.component_id}"
        )
        assert stage.component_id in COMPONENT_IDS, (
            f"목록에 없는 component_id: {stage.component_id}"
        )
        assert stage.component_id == stage.component_id.lower(), (
            f"camelCase 가 남았다 (OR-202): {stage.component_id}"
        )


def test_the_output_place_is_the_same_on_every_retry() -> None:
    """재시도해도 같은 위치 — 위 성질이 경로로 이어지는지 확인."""
    from ardp.app.orchestrator import uri

    rid = identity.run_id(12, COMPONENT, "main", 3)
    #: **경로가 곧 관리 ID 3개** — `run`(모듈)도 `file_id` 도 안 들어감.
    assert uri.run_prefix("ardp", 12, COMPONENT, rid) == f"s3://ardp/job/12/{COMPONENT}/{rid}/"


# ── OR-IF-002 · GET /health ──────────────────────────────────────────


def test_or_if_002_health_speaks_only_for_itself() -> None:
    """자기 자신만 말함. 뒤쪽을 모아 보여주면 우리 건강이 남의 건강에 묶임."""
    client, _ = _client(None)
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["component"] == "ardp-app-orchestrator"
    assert body["component_version"]


# ── OR-IF-001 · 콜백 신원 검사 (`OR-105`) ───────────────────────────


def test_or_if_001_a_callback_without_a_token_is_refused() -> None:
    """토큰 없는 콜백은 **404**.

    `run_id` 는 재료 넷만 알면 계산 가능하고 `NAMESPACE` 가 소스에 있음 —
    검사가 없으면 `job_id` 하나로 그 Job 의 모든 run 을 옮길 수 있음.
    """
    client, repo = _client(_run())
    response = client.post(f"/callback/{RUN_ID}", json=_body())

    assert response.status_code == 404
    assert not repo.calls, "거절했는데 전이까지 갔다"


def test_or_if_001_a_wrong_token_and_an_unknown_run_answer_identically() -> None:
    """**바이트까지 같은 응답.** 구분해 주면 `run_id` 존재 여부를 맞혀 볼 수 있음."""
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


def test_or_if_001_the_token_needs_a_secret() -> None:
    """비밀값이 비면 토큰을 «만들지 않음».

    빈 secret 으로 만든 토큰은 누구나 계산할 수 있으므로, 조용히 도는 대신 멈춤.
    """
    with pytest.raises(ValueError, match="ARDP_CALLBACK_SECRET"):
        identity.callback_token(RUN_ID, "")


def test_or_if_001_the_callback_url_carries_the_token() -> None:
    """컨테이너에 넘기는 주소가 `?t=` 를 담고 있음 — 경로는 계약대로 그대로."""
    import inspect

    from ardp.app.orchestrator.stages import external

    source = inspect.getsource(external)
    assert "/callback/{run.run_id}?t={run.callback_token}" in source, (
        "콜백 주소에 토큰이 안 실린다 (OR-105)"
    )


# ── OR-IF-001 · POST /callback/{run_id} ─────────────────────────────


def test_or_if_001_a_successful_callback_completes_the_run() -> None:
    """정상 경로. 컨테이너가 준 HTTP 주소를 «접어서» `s3://` 로 저장."""
    client, repo = _client(_run())
    response = _post(client)

    assert response.status_code == 200
    assert response.json()["outcome"] == "completed"
    call = repo.calls[0]
    #: 계보에는 `s3://` 가 남음 — 호스트가 박힌 주소는 「그때 그 환경에서만」 통함.
    assert call["result_uri"] == f"{PREFIX}document.json"
    assert call["component_version"] == "0.1.0"


def test_or_if_001_the_path_has_no_token_segment() -> None:
    """토큰은 «쿼리»이지 경로가 아님 (§2.2).

    경로 형태를 바꾸면 컨테이너가 받는 문자열 규칙이 바뀐 것으로 읽힌다.
    옛 `/callback/{run_id}/{token}` 은 라우트가 아니므로 404.
    """
    client, _ = _client(_run())
    stale = client.post(f"/callback/{RUN_ID}/{TOKEN}", json=_body())
    assert stale.status_code == 404


def test_or_if_001_completing_opens_the_next_stage_in_the_same_transaction() -> None:
    """다음 단계 run 을 «같은 트랜잭션»에서 생성.

    나뉘면 앞 run 은 끝났는데 다음 run 이 없는 자리가 생기고,
    그 대상은 조용히 멈춤 — 아무도 모르는 실패.
    """
    ingest = _run(component_id="ardp-connector", run="main")
    client, repo = _client(ingest)
    #: connector/main 의 다음은 extractor/main — `1-file` 이라 배리어가 아님.
    response = client.post(
        f"/callback/{ingest.run_id}?t={ingest.callback_token}",
        json={
            "success": True,
            "output_uri": f"{FILER}/ardp/job/{JOB}/ardp-connector/{ingest.run_id}/a.pdf",
            "component_version": "0.4.1",
        },
    )

    assert response.status_code == 200
    assert repo.opened, "다음 단계 run 이 안 생겼다 — 파이프라인이 끊긴다"
    next_run_id, next_component, next_run = repo.opened[0]
    assert (next_component, next_run) == ("ardp-extractor", "main")
    #: 다음 run 도 **계산된 신원**. 같은 순번(`ordinal`)을 이어받음.
    assert next_run_id == identity.run_id(JOB, "ardp-extractor", "main", 3)
    assert repo.committed == 1, "전이와 다음 run 생성이 한 트랜잭션이 아니다"


def test_or_if_001_the_last_stage_closes_the_job() -> None:
    """파이프라인 끝(`connector/deliver`)에서는 다음 run 을 안 만들고 Job 을 닫음.

    이게 없으면 Job 이 영원히 `RUNNING` — 화면은 멀쩡한데 끝난 줄 아무도 모름.
    """
    last = _run(component_id="ardp-connector", run="deliver")
    client, repo = _client(last)
    response = client.post(
        f"/callback/{last.run_id}?t={last.callback_token}",
        json={
            "success": True,
            "output_uri": f"{FILER}/ardp/job/{JOB}/ardp-connector/{last.run_id}/receipt.json",
            "component_version": "0.4.1",
        },
    )

    assert response.status_code == 200
    assert not repo.opened
    assert repo.settled_jobs == [JOB], "마지막 단계가 끝났는데 Job 을 안 닫았다"


def test_or_if_001_deliver_records_where_the_pack_landed() -> None:
    """`deliver` 가 끝나면 그 자리를 `job.delivered_uri` 에 적음 (`OR-203`).

    안 적으면 「팩이 어디로 갔나」에 답할 수 없고, 제품이 파는 것이 그 답이다.
    """
    last = _run(component_id="ardp-connector", run="deliver")
    client, repo = _client(last)
    client.post(
        f"/callback/{last.run_id}?t={last.callback_token}",
        json={
            "success": True,
            "output_uri": f"{FILER}/ardp/job/{JOB}/ardp-connector/{last.run_id}/receipt.json",
            "component_version": "0.4.1",
        },
    )

    assert repo.delivered, "deliver 가 끝났는데 delivered_uri 를 안 적었다"
    assert repo.delivered[0][0] == JOB


def test_or_if_001_a_repeated_callback_does_not_transition_twice() -> None:
    """**이미 끝난 run 도 200.**

    같은 콜백이 두 번 오는 건 정상(컨테이너 재시도). 여기에 4xx 를 주면
    컨테이너가 「내가 틀렸나」로 읽고 무한히 두드림.
    """
    client, repo = _client(_run(RunStatus.COMPLETED))
    response = _post(client)

    assert response.status_code == 200
    assert response.json()["outcome"] == "already"
    assert not repo.opened, "이미 끝난 run 이 다음 단계를 또 만들었다"


def test_or_if_001_an_unknown_run_is_refused() -> None:
    """모르는 run 은 404. 컨테이너는 재시도하지 않음."""
    client, _ = _client(None)
    response = _post(client)
    assert response.status_code == 404


def test_or_if_001_an_output_outside_our_prefix_is_refused() -> None:
    """우리가 준 자리 밖에 쓰고 그 주소를 돌려주는 것을 차단.

    컨테이너에 자격증명을 안 넘기는 대신 이 검사가 있음.
    """
    client, repo = _client(_run())
    response = _post(client, output_uri=f"{FILER}/ardp/job/99/{COMPONENT}/other/document.json")

    assert response.status_code == 422
    assert not repo.calls, "거절했는데 저장까지 갔다"


def test_or_if_001_an_address_from_another_store_is_refused() -> None:
    """뿌리(`ARDP_S3_FILER_URL`)를 벗어난 주소도 거절."""
    client, _ = _client(_run())
    response = _post(
        client, output_uri=f"http://attacker.example/ardp/job/12/{COMPONENT}/x/y.json"
    )
    assert response.status_code == 422


def test_or_if_001_a_success_without_an_address_is_refused() -> None:
    """「성공인데 어디에 썼는지 모른다」는 성공이 아님 — 다음 단계 입력이 없음."""
    client, _ = _client(_run())
    response = _post(client, output_uri=None)
    assert response.status_code == 422


def test_or_if_001_a_failure_callback_is_accepted_and_counted() -> None:
    """실패도 «알림». 200 으로 받고, 실패로 세는 것은 우리 안에서."""
    client, repo = _client(_run())
    response = client.post(
        f"/callback/{RUN_ID}?t={TOKEN}",
        json={"success": False, "error": "237장 중 200장만 됐다"},
    )

    assert response.status_code == 200
    assert response.json()["outcome"] == "failed"
    assert repo.calls[0]["error"] == "237장 중 200장만 됐다"
    assert not repo.opened, "실패했는데 다음 단계를 만들었다"


def test_or_if_001_the_note_reaches_the_lineage() -> None:
    """§2.2 의 `note` 는 계보(`pipeline_run_event.extra`)로 들어감.

    계약이 「필요정보 기록」이라고만 정했으므로 모양을 강제하지 않고 그대로 보관.
    """
    client, repo = _client(_run())
    _post(client, note={"pages": 237, "engine": "PP-OCRv5"})

    assert repo.calls[0]["note"] == {"pages": 237, "engine": "PP-OCRv5"}


def test_or_if_001_a_note_that_is_not_an_object_does_not_break_us() -> None:
    """`note` 에 문자열이 와도 422 를 내지 않음.

    계약이 모양을 안 정했으므로 타입을 강제하면 「메모 한 줄」이 곧 다운타임.
    """
    client, repo = _client(_run())
    response = _post(client, note="237장 처리")

    assert response.status_code == 200
    assert repo.calls[0]["note"] == {"note": "237장 처리"}


def test_or_if_001_unknown_fields_pass_through_instead_of_breaking_us() -> None:
    """컨테이너가 필드를 늘렸다고 죽지 않음.

    422 를 내면 「필드를 하나 더하는 일」이 곧 다운타임.
    """
    client, _ = _client(_run())
    response = _post(client, pages=237, engine="PP-OCRv5")
    assert response.status_code == 200


# ── OR-IF-001 · n-file 배리어 (`OR-204`) ────────────────────────────


def test_or_if_001_a_barrier_waits_for_the_last_sibling() -> None:
    """다음 단계가 `n-file` 이면 Job 의 앞단계가 «전부» 끝나야 1건이 생김.

    아직 남았으면 아무것도 안 만듦 — 마지막 콜백이 그 자리를 맡는다.
    """
    client, repo = _client(_run())  # extractor/main → domain-agent/main (n-file)
    repo.open_in_job = 2  # 형제 둘이 아직 돌고 있음
    _post(client)

    assert not repo.opened, "형제가 남았는데 배리어를 넘었다 — n-file 이 여러 건 생긴다"


def test_or_if_001_the_barrier_opens_exactly_one_run_for_the_job() -> None:
    """마지막 형제가 끝나면 Job 당 **1건**. `ordinal=0` 이라 신원이 하나로 결정됨.

    두 콜백이 동시에 와도 `run_id` 가 같으므로 `ON CONFLICT` 가 1건으로 접는다.
    """
    client, repo = _client(_run())
    repo.open_in_job = 0
    _post(client)

    assert len(repo.opened) == 1
    next_run_id, next_component, next_run = repo.opened[0]
    assert (next_component, next_run) == ("ardp-domain-agent", "main")
    assert next_run_id == identity.run_id(JOB, "ardp-domain-agent", "main", 0), (
        "n-file 의 ordinal 이 0 이 아니다 — Job 당 1건이 보장되지 않는다"
    )


def test_or_if_001_deliver_without_a_destination_stops_loudly() -> None:
    """목적지가 없으면 **조용히 건너뛰지 않고** Job 을 닫음 (`OR-203`).

    팩을 만들어 놓고 안 보내면 화면은 `DONE` 인데 고객에게는 아무것도 안 간다.
    """
    packaged = _run(component_id="ardp-packager", run="main")
    job = Job(
        job_id=JOB,
        title="목적지 없음",
        status=JobStatus.RUNNING,
        destination_connection_id=None,
    )
    client, repo = _client(packaged, job=job)
    repo.open_in_job = 0
    client.post(
        f"/callback/{packaged.run_id}?t={packaged.callback_token}",
        json={
            "success": True,
            "output_uri": f"{FILER}/ardp/job/{JOB}/ardp-packager/{packaged.run_id}/bundle.tar.gz",
            "component_version": "0.1.0",
        },
    )

    assert not repo.opened, "목적지가 없는데 deliver run 을 만들었다"
    assert repo.aborted, "목적지가 없는데 Job 을 안 닫았다 — 조용한 실패다"
    assert "목적지" in repo.aborted[0][1]


# ── OR-IF-003 · POST /jobs ──────────────────────────────────────────


def test_or_if_003_a_job_is_created_as_a_draft() -> None:
    """생성은 `DRAFT`. **자동으로 안 돎** — 저장만 하고 닫은 Job 이 밤사이 돌면 안 됨."""
    client, repo = _client(None)
    response = client.post(
        "/jobs",
        json={
            "title": "8월 배포",
            "destination_connection_id": 7,
            "domain_code": "insurance",
            "files": [
                {
                    "ordinal": 0,
                    "connection_id": 1,
                    "source": "fs",
                    "source_uri": "file://nas/a.pdf",
                    "source_version": "v1",
                }
            ],
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "DRAFT", "생성하자마자 돌기 시작한다"
    assert body["job_id"] == 1001
    assert repo.created[0]["files"] == 1


def test_or_if_003_the_ledger_ordinal_comes_from_the_caller() -> None:
    """`ordinal` 은 부르는 쪽이 정함 — **`run_id` 재료**라 job 안에서 고정이어야 함.

    시간·랜덤으로 매기면 재시도마다 산출물 자리가 달라진다.
    """
    from ardp.app.orchestrator.api import JobFileIn

    assert "ordinal" in JobFileIn.model_fields, "원장 순번을 받지 않는다"
    assert JobFileIn.model_fields["ordinal"].is_required(), (
        "ordinal 에 기본값이 있다 — 우리가 매기면 대상마다 고정이라는 보장이 없다"
    )


# ── OR-IF-004 · POST /jobs/{job_id}/start ───────────────────────────


def test_or_if_004_starting_moves_a_draft_to_running() -> None:
    """상태만 옮김. run 생성은 센서가 함 — 화면 요청이 10만 행 INSERT 를 기다리면 안 됨."""
    job = Job(job_id=JOB, title="8월 배포", status=JobStatus.DRAFT)
    client, repo = _client(None, job=job)
    response = client.post(f"/jobs/{JOB}/start")

    assert response.status_code == 200
    assert response.json()["status"] == "RUNNING"
    assert repo.started == [JOB]


def test_or_if_004_starting_twice_is_refused_with_the_current_state() -> None:
    """이미 `RUNNING` 인 Job 을 또 시작하면 409 + 지금 상태를 알려 줌.

    200 으로 답하면 「눌렀는데 아무 일도 안 일어났다」가 성공으로 보인다.
    """
    client, _ = _client(None)  # 기본 Job 은 RUNNING
    response = client.post(f"/jobs/{JOB}/start")

    assert response.status_code == 409
    assert "RUNNING" in response.json()["error"]


def test_or_if_004_an_unknown_job_is_refused() -> None:
    client, _ = _client(None)
    assert client.post("/jobs/9999/start").status_code == 404


# ── OR-IF-005 · GET /jobs/{job_id} ──────────────────────────────────


def test_or_if_005_a_new_job_already_shows_five_stages() -> None:
    """run 이 0건이어도 `pipeline` 이 **5개**.

    「아직 안 왔다」와 「없다」는 다른 사건 — 빈 배열을 주면 화면이 둘을 구분 못 함.
    """
    client, repo = _client(None)
    repo.stage_counts = lambda job_id: {}  # noqa: ARG005 — run 이 아직 없음
    body = client.get(f"/jobs/{JOB}").json()

    assert len(body["pipeline"]) == 5
    assert [s["sequence_no"] for s in body["pipeline"]] == [1, 2, 3, 4, 5]
    assert {s["status"] for s in body["pipeline"]} == {"PENDING"}


def test_or_if_005_the_progress_is_a_query_not_a_column() -> None:
    """진행은 «조회»로 만듦 (SDD D-4). 저장하면 상태가 두 곳이 되고 갈린다."""
    client, _ = _client(None)
    body = client.get(f"/jobs/{JOB}").json()

    first = next(s for s in body["pipeline"] if s["sequence_no"] == 1)
    assert (first["component_id"], first["run"]) == ("ardp-connector", "main")
    assert (first["status"], first["total"], first["completed"]) == ("COMPLETED", 3, 3)
    #: 뒤 단계는 아직 행이 없으므로 PENDING.
    last = next(s for s in body["pipeline"] if s["sequence_no"] == 5)
    assert last["status"] == "PENDING"


def test_or_if_005_the_connector_appears_twice_with_different_runs() -> None:
    """`ardp-connector` 가 1번(`main`)과 5번(`deliver`)에 두 번 — 짝이 신원 (SDD D-1)."""
    client, _ = _client(None)
    body = client.get(f"/jobs/{JOB}").json()

    connector = [s for s in body["pipeline"] if s["component_id"] == "ardp-connector"]
    assert len(connector) == 2
    assert {s["run"] for s in connector} == {"main", "deliver"}


def test_or_if_005_the_run_list_is_readable() -> None:
    client, _ = _client(_run())
    body = client.get(f"/jobs/{JOB}/runs").json()

    assert body["runs"][0]["run_id"] == RUN_ID
    assert body["runs"][0]["component_id"] == COMPONENT


def test_or_if_005_an_unknown_job_is_refused() -> None:
    client, _ = _client(None)
    assert client.get("/jobs/9999").status_code == 404


# ── OR-IF-006 · GET /runs/{run_id} ──────────────────────────────────


def test_or_if_006_a_run_carries_its_lineage() -> None:
    """계보 정본은 `pipeline_run_event`. 시도 이력이 재구성돼야 함."""
    client, _ = _client(_run())
    body = client.get(f"/runs/{RUN_ID}").json()

    assert body["run_id"] == RUN_ID
    assert [e["status"] for e in body["events"]] == ["STARTED", "SUCCEEDED"]
    assert body["events"][1]["component_version"] == "0.1.0"


def test_or_if_006_the_run_never_leaks_its_token() -> None:
    """조회 응답에 `callback_token` 이 없음.

    있으면 조회 권한 하나가 곧 전이 권한이 된다.
    """
    client, _ = _client(_run())
    body = client.get(f"/runs/{RUN_ID}").json()

    assert "callback_token" not in body
    assert TOKEN not in client.get(f"/jobs/{JOB}/runs").text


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
