"""계약 — 5단계 파이프라인이 «실제» Postgres 와 «실제» HTTP 로 한 바퀴 돈다

가짜 저장소·가짜 HTTP 로는 검증되지 않는 것들이 있다.

    조건부 UPDATE 가 두 번째 콜백에 0행을 내는가     — 파이썬 흉내로는 항상 통과
    `run_id` PK 가 배리어를 1건으로 접는가            — 동시 콜백은 DB 만이 판정
    `fail()` 이 시도 행을 닫고 다음 행을 여는가       — SQL 두 문장의 일
    `Transient` 가 시도 행을 안 건드리는가            — 상태와 행이 같이 움직임

컴포넌트는 `tools/fake_processor.py` 를 포트별로 띄워 흉내낸다 — 이미지 없이도
계약(§2.1 · §2.2)의 컨테이너 쪽 표면은 같다.

인프라가 없으면 **건너뛴다.** 실패로 두면 인프라 없이 작업하는 사람이 이 파일을
지우게 되고, 그러면 계약이 사라진다.

    make infra-up   으로 띄운다 (Postgres :5432)
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
import uuid
from contextlib import closing
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FAKE = REPO / "tools" / "fake_processor.py"

psycopg = pytest.importorskip("psycopg", reason="psycopg 가 없다 — make install")
from psycopg.types.json import Json  # noqa: E402

#: 오케스트레이터의 내부를 «경로로» 연다 — 소스 루트가 전원 `src` 라 이름으로는
#: 못 부른다. 지목은 «배포 이름»으로 한다.
from tests.architecture.test_01_boundary import load  # noqa: E402

_ORCH = "ardp-app-orchestrator"

identity = load(_ORCH, "identity")
uri = load(_ORCH, "uri")
external = load(_ORCH, "stages.external")

_transitions = load(_ORCH, "adapters.transitions")
Transitions, connect = _transitions.Transitions, _transitions.connect

_table = load(_ORCH, "stages.table")
PIPELINE, first_stage = _table.PIPELINE, _table.first_stage

_state = load(_ORCH, "state")
JobStatus, RunStatus = _state.JobStatus, _state.RunStatus

create_app = load(_ORCH, "api").create_app
OrchestratorSettings = load(_ORCH, "settings").OrchestratorSettings

SECRET = "contract-secret"


# ── 인프라 ───────────────────────────────────────────────────────────


def _free_port() -> int:
    with closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def dsn() -> str:
    """`ARDP_PG_DSN` 으로 실제 Postgres. 스키마가 없으면 건너뛴다."""
    try:
        settings = OrchestratorSettings(
            orchestrator_callback_url="http://unused",
            callback_secret=SECRET,
        )
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"설정을 못 읽었다 ({type(exc).__name__}) — 루트 .env 를 만든다")

    try:
        with psycopg.connect(settings.pg_dsn, connect_timeout=3) as conn:
            have = {
                r[0]
                for r in conn.execute(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'ardp'"
                ).fetchall()
            }
    except Exception as exc:  # noqa: BLE001 — 어떤 연결 실패든 «없는 것»으로 본다
        pytest.skip(f"Postgres 에 닿지 못했다 ({type(exc).__name__}) — make infra-up")

    if "orc_run" not in have:
        pytest.skip(
            "ardp.orc_run 이 없다 — uv run --package ardp-app-orchestrator python -m src migrate"
        )
    return settings.pg_dsn


@pytest.fixture(scope="module")
def components() -> dict[str, str]:
    """가짜 프로세서. 파이프라인의 컴포넌트마다 하나씩 (connector 는 둘을 겸함).

    **표준 라이브러리만 쓰는 프로세스로 띄운다** — 「어느 venv 에 무엇이 깔렸는가」에
    묶이면 필요한 순간에 안 돈다.
    """
    if not FAKE.exists():
        pytest.skip(f"{FAKE} 가 없다")

    procs: list[subprocess.Popen] = []
    urls: dict[str, str] = {}
    #: `runs` 는 그 컴포넌트가 «여는» 모듈. packager 는 둘을 연다.
    opens: dict[str, list[str]] = {}
    for stage in PIPELINE:
        opens.setdefault(stage.component, []).append(stage.module_nm)

    try:
        for component, runs in opens.items():
            port = _free_port()
            procs.append(
                subprocess.Popen(  # noqa: S603
                    #: `--runs` 는 쉼표로 «한 인자». 여러 인자로 주면 argparse 가
                    #: 두 번째를 위치 인자로 읽고 즉시 죽는다.
                    [
                        sys.executable,
                        str(FAKE),
                        str(port),
                        "--delay",
                        "0",
                        "--runs",
                        ",".join(runs),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
            urls[component] = f"http://127.0.0.1:{port}"
        _wait_for(urls.values())
        yield urls
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            proc.wait(timeout=10)


def _wait_for(urls, timeout: float = 15.0) -> None:
    """`/health` 가 200 을 줄 때까지. 안 뜨면 건너뛴다 — 우리 코드 문제가 아니다."""
    import urllib.error
    import urllib.request

    deadline = time.monotonic() + timeout
    for url in urls:
        while True:
            try:
                with urllib.request.urlopen(f"{url}/health", timeout=1) as response:  # noqa: S310
                    if response.status == 200:
                        break
            except (urllib.error.URLError, OSError):
                pass
            if time.monotonic() > deadline:
                pytest.skip(f"가짜 프로세서가 안 떴다: {url}")
            time.sleep(0.1)


@pytest.fixture
def settings(dsn: str, components: dict[str, str], callback_url: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=dsn,
        orchestrator_callback_url=callback_url,
        callback_secret=SECRET,
        connector_url=components["connector"],
        extractor_url=components["extractor"],
        domain_context_semantic_url=components["domain_context_semantic"],
        domain_context_relation_url=components["domain_context_relation"],
        packager_url=components["packager"],
        max_attempt_count=3,
        chunk_size=50,
    )


@pytest.fixture
def callback_url() -> str:
    """가짜가 부를 «주소». 문을 여는 것은 `listening` 이 한다.

    주소를 먼저 정하는 이유 — `settings` 가 이 값을 들고 만들어져야 하고,
    문은 그 `settings` 로 열리기 때문이다.
    """
    return f"http://127.0.0.1:{_free_port()}"


@pytest.fixture
def listening(settings: OrchestratorSettings, callback_url: str):
    """콜백 문을 실제로 연다 (:임의포트). 가짜가 진짜 HTTP 로 여기에 POST 한다.

    `http="h11"` 을 명시하는 이유는 `serve()` 와 같다 — 공유 venv 의 httptools 가
    보이면 uvicorn 이 그것을 집고, 포트는 LISTENING 인데 요청이 전부 멈춘다.
    """
    import threading

    import uvicorn

    port = int(callback_url.rsplit(":", 1)[1])
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(settings), host="127.0.0.1", port=port, log_level="error", http="h11"
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not server.started:
        if time.monotonic() > deadline:
            pytest.skip("콜백 문이 안 떴다")
        time.sleep(0.05)
    yield callback_url
    server.should_exit = True
    thread.join(timeout=5)


# ── 데이터 ───────────────────────────────────────────────────────────


@pytest.fixture
def job(settings: OrchestratorSettings):
    """파일 3건짜리 Job 을 만들어 대기열까지 올린다. 끝나면 지운다.

    Job 생성 = 1단계 run 이 `REGISTERED` 로 등록 (그 행들이 대상 목록).
    시작 = `RUNNING` + `activate()` 로 `REQUESTED` (대기열 진입).
    `ON DELETE CASCADE` 라 job 한 줄을 지우면 run 이 같이 사라진다.
    """
    title = f"contract-{uuid.uuid4().hex[:8]}"
    stage = first_stage()
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        module = repo.module(stage.component_nm, stage.module_nm)
        assert module is not None, "카탈로그가 비었다 — migrate 를 돌린다"
        job_id = repo.create_job(title=title, parameters={"domain_code": "contract"})
        #: 목적지는 `parameters` 가 아니라 **접속 정보 사본**이다 (schema/ddl/003) —
        #: 없으면 packager 완료 시점에 `open_next` 가 Job 을 ABORT 한다 (OR-203).
        #: 사본은 `con_connections` 의 destination 행에서 복사하므로 그 행부터 놓는다.
        destination_id = conn.execute(
            "INSERT INTO ardp.con_connections"
            " (name, connection_type, direction_type, config, secret)"
            " VALUES (%s, 'ftp', 'destination', %s, NULL) RETURNING connection_id",
            (f"{title}-dest", Json({"host": "127.0.0.1", "port": 21})),
        ).fetchone()["connection_id"]
        repo.snapshot_destination(job_id, destination_id)
        for i in range(3):
            source = f"s3://ardp/source/{title}/{i}.pdf"
            repo.open_run(
                #: 커넥션 사본이 없는 1단계 픽스처 — `job_connection_id` 는 None(=0)이다.
                run_id=identity.run_id(job_id, module.module_id, None, source),
                job_id=job_id,
                module_id=module.module_id,
                run_type=stage.run_type,
                input_uri=source,
                status=RunStatus.REGISTERED,
            )
        repo.start_job(job_id)
        repo.activate(job_id)
        repo.commit()
    yield job_id
    with connect(settings.pg_dsn) as conn:
        conn.execute("DELETE FROM ardp.orc_job WHERE job_id = %s", (job_id,))
        conn.execute("DELETE FROM ardp.con_connections WHERE connection_id = %s", (destination_id,))
        conn.commit()


def _dispatch(settings: OrchestratorSettings, monkeypatch, component_nm: str, module_nm: str):
    """`run_submit` 은 설정을 스스로 읽으므로 이 픽스처 값으로 바꿔 끼운다."""
    monkeypatch.setattr(
        "ardp_app_orchestrator.stages.external.OrchestratorSettings", lambda: settings
    )
    return external.run_submit(component_nm, module_nm, run_ref=f"contract-{uuid.uuid4().hex[:6]}")


def _runs(settings: OrchestratorSettings, job_id: int):
    with connect(settings.pg_dsn) as conn:
        return Transitions(conn).runs_of_job(job_id)


def _wait_until(check, timeout: float = 20.0):
    """콜백은 «다른 스레드»에서 온다. 상태가 바뀔 때까지 기다린다."""
    deadline = time.monotonic() + timeout
    while True:
        value = check()
        if value:
            return value
        if time.monotonic() > deadline:
            return None
        time.sleep(0.2)


def _summary(settings, job_id) -> dict:
    return {
        f"{r.component_nm}/{r.module_nm}#{r.run_id[:8]}": f"{r.status.value}(seq={r.attempt_seq})"
        for r in _runs(settings, job_id)
    }


# ── ① 한 바퀴 ────────────────────────────────────────────────────────


def test_the_pipeline_runs_end_to_end(settings, listening, job, monkeypatch) -> None:
    """파일 3건 Job 이 5단계를 지나 `DONE` 이 된다.

    확인하는 것 넷:

    - `1-file` 단계는 **파일 수만큼**, `n-file` 단계는 **Job 당 1건**
    - 의미 분석은 파일별 3건, 관계 분석 배리어는 의미 분석 3건이 끝난 뒤 열린다
    - `publishing` 이 끝나면 「팩이 어디로 갔나」가 그 run 의 `output_uri` 로 남는다
    - 모든 `run_id` 가 재료 셋으로 «재현»된다 — 계보가 계산으로 검증된다
    """
    expected = {
        ("ardp-connector", "main"): 3,
        ("ardp-extractor", "main"): 3,
        ("ardp-domain-context-semantic", "semantic_analysis"): 3,
        ("ardp-domain-context-relation", "relation_analysis"): 1,
        ("ardp-packager", "bundling"): 1,
        ("ardp-packager", "publishing"): 1,
    }

    for stage in PIPELINE:
        _dispatch(settings, monkeypatch, stage.component_nm, stage.module_nm)
        key = (stage.component_nm, stage.module_nm)
        done = _wait_until(
            lambda k=key: (
                sum(
                    1
                    for r in _runs(settings, job)
                    if (r.component_nm, r.module_nm) == k and r.status is RunStatus.COMPLETED
                )
                == expected[k]
            )
        )
        assert done, f"{key} 가 {expected[key]}건 완료되지 않았다: {_summary(settings, job)}"

    runs = _runs(settings, job)
    actual: dict = {}
    for run in runs:
        key = (run.component_nm, run.module_nm)
        actual[key] = actual.get(key, 0) + 1
    assert actual == expected, f"단계별 run 수가 다르다: {actual}"

    #: 모든 run 이 이 Job 의 것이고, 신원이 «계산»으로 재현된다.
    for run in runs:
        assert run.job_id == job
        #: `job_connection_id` 도 재료다 — publishing 은 목적지 사본 id, 나머지는 None(=0).
        assert run.run_id == identity.run_id(
            job, run.module_id, run.job_connection_id, run.input_uri
        )
        #: 산출물이 우리가 «준» 자리 밑에 있다 — 그 자리도 계산이다.
        assert run.output_uri and run.output_uri.startswith(
            uri.run_prefix(settings.s3_bucket, job, run.component_id, run.run_id)
        )

    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        closed = repo.job(job)
        last = PIPELINE[-1]
        publishing = repo.module(last.component_nm, last.module_nm)
        delivered = repo.stage_output(job, publishing.module_id)
    assert closed.status is JobStatus.DONE, f"Job 이 안 닫혔다: {closed.status}"
    assert delivered, "publishing 이 끝났는데 「팩이 어디로 갔나」가 비었다"


# ── ② 배리어 ─────────────────────────────────────────────────────────


def test_each_extracted_file_opens_a_semantic_run(settings, listening, job, monkeypatch):
    """extract run 3건의 산출물마다 의미 분석 run 이 1건씩 생긴다."""
    _dispatch(settings, monkeypatch, "ardp-connector", "main")
    assert _wait_until(
        lambda: sum(1 for r in _runs(settings, job) if r.component_nm == "ardp-extractor") == 3
    ), f"수집 3건이 추출 3건으로 안 이어졌다: {_summary(settings, job)}"

    #: 추출 전에는 의미 분석 run 이 없다.
    assert not [r for r in _runs(settings, job) if r.component_nm == "ardp-domain-context-semantic"]

    _dispatch(settings, monkeypatch, "ardp-extractor", "main")
    analyze = _wait_until(
        lambda: (
            runs
            if len(
                runs := [
                    r
                    for r in _runs(settings, job)
                    if (r.component_nm, r.module_nm)
                    == ("ardp-domain-context-semantic", "semantic_analysis")
                ]
            )
            == 3
            else None
        )
    )
    assert analyze, f"파일별 의미 분석 3건이 생기지 않았다: {_summary(settings, job)}"
    extracted = [r for r in _runs(settings, job) if r.component_nm == "ardp-extractor"]
    assert {r.input_uri for r in analyze} == {r.output_uri for r in extracted}


def test_simultaneous_semantic_callbacks_still_open_relation_barrier(
    settings, listening, job, monkeypatch
):
    """의미 분석 3건의 콜백이 **동시에** 와도 관계 추출 배리어가 열린다 (`OR-204`).

    ── 여기서 재현되는 결함 ────────────────────────────────────────
    READ COMMITTED 에서는 콜백끼리 서로의 «아직 안 커밋된» `COMPLETED` 를 못 본다.
    그래서 셋 다 「형제가 아직 남았다」로 판정하고 **아무도 배리어를 안 연다** —
    run 은 전부 `COMPLETED` 인데 다음 단계가 없는 Job 이 남는다.

    **화면은 멀쩡하고, 스윕도 못 잡는다** — 스윕은 `RUNNING` 만 보기 때문이다.
    `lock_stage()` 가 그 판정을 직렬화한다.

    가짜의 `--delay 0` 이 세 콜백을 거의 같은 순간에 보내므로, 이 테스트가
    그 조건을 실제로 만든다.
    """
    _dispatch(settings, monkeypatch, "ardp-connector", "main")
    assert _wait_until(
        lambda: (
            sum(
                1
                for r in _runs(settings, job)
                if r.component_nm == "ardp-extractor" and r.status is RunStatus.REQUESTED
            )
            == 3
        )
    ), f"추출 3건이 안 생겼다: {_summary(settings, job)}"

    #: 3건을 «한 번에» 보내 의미 분석 run 을 파일별로 만든다.
    _dispatch(settings, monkeypatch, "ardp-extractor", "main")
    assert _wait_until(
        lambda: (
            sum(
                1
                for r in _runs(settings, job)
                if (r.component_nm, r.module_nm)
                == ("ardp-domain-context-semantic", "semantic_analysis")
                and r.status is RunStatus.REQUESTED
            )
            == 3
        )
    ), f"의미 분석 3건이 안 생겼다: {_summary(settings, job)}"
    _dispatch(settings, monkeypatch, "ardp-domain-context-semantic", "semantic_analysis")

    relation = _wait_until(
        lambda: [
            r
            for r in _runs(settings, job)
            if (r.component_nm, r.module_nm)
            == ("ardp-domain-context-relation", "relation_analysis")
        ]
    )
    extract_done = [
        r
        for r in _runs(settings, job)
        if r.component_nm == "ardp-extractor" and r.status is RunStatus.COMPLETED
    ]
    assert len(extract_done) == 3, f"추출이 다 안 끝났다: {_summary(settings, job)}"
    assert relation, (
        "의미 분석 3건이 전부 COMPLETED 인데 관계 추출 배리어가 안 열렸다. "
        f"{_summary(settings, job)}"
    )
    assert len(relation) == 1, f"배리어가 여러 건을 열었다: {_summary(settings, job)}"


# ── ③ 「나쁜 순간」이 실패가 아님 ────────────────────────────────────


def test_an_unreachable_component_does_not_count_as_a_failure(settings, job, monkeypatch):
    """컴포넌트가 안 떠 있으면 4주기를 돌려도 시도 행이 «1차 그대로».

    이것이 무중단 교체가 걸려 있는 자리다 — 교체가 90초 걸린다고 그 배치의
    run 이 영구 `FAILED` 로 격리되면 안 된다.
    """
    down = settings.model_copy(update={"connector_url": f"http://127.0.0.1:{_free_port()}"})

    for _ in range(4):
        _dispatch(down, monkeypatch, "ardp-connector", "main")

    ingest = [r for r in _runs(settings, job) if r.component_nm == "ardp-connector"]
    assert ingest, "1단계 run 이 없다"
    assert all(r.status is RunStatus.REQUESTED for r in ingest), "안 닿는 것을 실패로 다뤘다"
    assert all(r.attempt_seq == 1 for r in ingest), (
        f"연결 거부가 시도 행을 늘렸다 — 교체 중 순단이 곧 격리다: {_summary(settings, job)}"
    )


def test_an_unopened_module_fails_on_the_first_try(settings, listening, job, monkeypatch):
    """표가 컴포넌트가 «안 여는» 모듈을 가리키면 404 → **1회에 `FAILED`**.

    한계를 기다리지 않는다 — 다시 보내도 같은 답이기 때문이다.
    한계까지 두드리면 잘못된 표 하나가 배치 전체 × `max_attempt` 만큼의 요청이 된다.

    ── 왜 `--quiet-runs` 인가 ──────────────────────────────────────
    `/health` 의 `runs` 는 계약의 **선택** 필드다. 실어 보내는 컴포넌트는
    제출 «전»에 걸러지지만(`run_submit` 의 가드), 안 실어 보내면 확인할 길이 없고
    틀린 표는 «실행 시점 404» 로만 드러난다. 그 경로를 여기서 태운다.
    """
    port = _free_port()
    proc = subprocess.Popen(  # noqa: S603
        #: `scan` 만 열고 `main` 은 안 여는 컴포넌트. `/health` 는 그 사실을 안 알린다.
        [sys.executable, str(FAKE), str(port), "--delay", "0", "--runs", "scan", "--quiet-runs"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for([f"http://127.0.0.1:{port}"])
        mute = settings.model_copy(update={"connector_url": f"http://127.0.0.1:{port}"})
        _dispatch(mute, monkeypatch, "ardp-connector", "main")
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    failed = [
        r
        for r in _runs(settings, job)
        if r.component_nm == "ardp-connector" and r.status is RunStatus.FAILED
    ]
    assert len(failed) == 3, f"모르는 모듈이 1회에 확정되지 않았다: {_summary(settings, job)}"
    assert all(r.attempt_seq == 1 for r in failed), "영구 실패인데 다음 시도 행이 열렸다"


def test_a_reported_module_mismatch_stops_before_claiming(settings, job, monkeypatch):
    """반대로 `runs` 를 «싣는» 컴포넌트면 제출 «전»에 시끄럽게 멈춘다.

    보내 봐야 전부 404 이므로 집지 않는 것이 싸다. 조용히 넘기면 그 배치가
    통째로 실패로 쌓이고, 원인은 표에 있는데 로그는 컴포넌트를 가리킨다.
    """
    port = _free_port()
    proc = subprocess.Popen(  # noqa: S603
        #: `main` 을 안 열고, 여는 목록을 `/health` 에 «싣는» 컴포넌트.
        [sys.executable, str(FAKE), str(port), "--delay", "0", "--runs", "parse"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for([f"http://127.0.0.1:{port}"])
        loud = settings.model_copy(update={"extractor_url": f"http://127.0.0.1:{port}"})

        with pytest.raises(ValueError, match="모듈을 열지 않는다"):
            _dispatch(loud, monkeypatch, "ardp-extractor", "main")
    finally:
        proc.terminate()
        proc.wait(timeout=10)


# ── ④ 콜백의 규약 ────────────────────────────────────────────────────


def test_the_same_callback_twice_transitions_once(settings, listening, job, monkeypatch):
    """같은 콜백이 두 번 와도 전이는 1회. **둘 다 200.**

    두 번째에 4xx 를 주면 컨테이너가 「내가 틀렸나」로 읽고 무한히 두드린다.
    조건부 UPDATE 가 0행을 내는 것이 이 성질의 실체다.
    """
    import json
    import urllib.request

    _dispatch(settings, monkeypatch, "ardp-connector", "main")
    assert _wait_until(
        lambda: [
            r
            for r in _runs(settings, job)
            if r.component_nm == "ardp-connector" and r.status is RunStatus.COMPLETED
        ]
    ), f"1단계가 안 끝났다: {_summary(settings, job)}"

    done = next(
        r
        for r in _runs(settings, job)
        if r.component_nm == "ardp-connector" and r.status is RunStatus.COMPLETED
    )
    body = json.dumps(
        {
            "status": "COMPLETED",
            "status_msg": "again",
            "output_uri": done.output_uri,
            "component_version": "fake-0.1.0",
        }
    ).encode()
    #: 토큰은 저장돼 있지 않다 — 계약대로 «계산»해 싣는다.
    token = identity.callback_token(done.run_id, SECRET)
    url = f"{listening}/callback/{done.run_id}?t={token}"
    request = urllib.request.Request(  # noqa: S310
        url, data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
        assert response.status == 200, "이미 끝난 run 에 4xx 를 줬다 — 컨테이너가 무한히 두드린다"
        assert json.loads(response.read())["outcome"] == "already"

    #: 다음 단계 run 이 «늘지» 않았다 — 두 번째 콜백이 아무것도 안 만들었다.
    extract = [r for r in _runs(settings, job) if r.component_nm == "ardp-extractor"]
    assert len(extract) == 3, f"중복 콜백이 다음 단계를 또 만들었다: {_summary(settings, job)}"


def test_a_callback_without_a_token_is_refused(settings, listening, job, monkeypatch):
    """토큰 없는 콜백은 404 이고 **상태가 안 바뀐다**."""
    import json
    import urllib.error
    import urllib.request

    target = _runs(settings, job)[0]

    body = json.dumps({"status": "COMPLETED", "output_uri": "http://x/y"}).encode()
    request = urllib.request.Request(  # noqa: S310
        f"{listening}/callback/{target.run_id}",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(request, timeout=10)  # noqa: S310
    assert caught.value.code == 404

    after = next(r for r in _runs(settings, job) if r.run_id == target.run_id)
    assert after.status is RunStatus.REQUESTED, "토큰 없는 콜백이 상태를 옮겼다"


# ── ⑤ 대상 0건 Job ──────────────────────────────────────────────────


def test_a_job_with_no_targets_is_closed_once(settings) -> None:
    """대상이 0건이면 `FAILED` 로 닫히고 시작 후보에서 빠진다 (`OR-103`).

    안 닫으면 `jobs_without_runs` 의 영구 후보로 남아 센서가 30초마다 빈 런을 띄운다.
    """
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        job_id = repo.create_job(title=f"empty-{uuid.uuid4().hex[:8]}", parameters={})
        repo.start_job(job_id)
        repo.commit()

    try:
        with connect(settings.pg_dsn) as conn:
            repo = Transitions(conn)
            assert job_id in repo.jobs_without_runs(limit=500), "시작 후보에 안 들어갔다"
            assert repo.abort_job(job_id, "대상 파일이 없음 — 등록된 run 이 0건")
            repo.commit()

        with connect(settings.pg_dsn) as conn:
            repo = Transitions(conn)
            closed = repo.job(job_id)
            assert closed.status is JobStatus.FAILED
            assert closed.status_msg and "대상 파일이 없" in closed.status_msg
            assert job_id not in repo.jobs_without_runs(limit=500), "닫혔는데 아직 후보다"
    finally:
        with connect(settings.pg_dsn) as conn:
            conn.execute("DELETE FROM ardp.orc_job WHERE job_id = %s", (job_id,))
            conn.commit()


# ── ⑥ 계보 — 시도가 «행»이다 ────────────────────────────────────────


def test_the_attempt_history_is_rows(settings, listening, job, monkeypatch) -> None:
    """시도 이력이 run 행 자체로 남는다 — 별도 계보 테이블이 없다.

    실패하는 컴포넌트로 3주기를 돌리면 **행이 셋**이고 사유가 각자 남는다.
    카운터 모델이면 마지막 한 줄로 뭉개졌을 것이다.
    """
    port = _free_port()
    proc = subprocess.Popen(  # noqa: S603
        [sys.executable, str(FAKE), str(port), "--delay", "0", "--fail"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_for([f"http://127.0.0.1:{port}"])
        failing = settings.model_copy(update={"connector_url": f"http://127.0.0.1:{port}"})

        target = _runs(settings, job)[0]
        for _ in range(settings.max_attempt_count):
            _dispatch(failing, monkeypatch, "ardp-connector", "main")
            #: 실패 콜백이 «다른 스레드»로 온다 — 시도 행이 닫힐 때까지 기다린다.
            assert _wait_until(
                lambda: (
                    not any(
                        r.status is RunStatus.RUNNING
                        for r in _runs(settings, job)
                        if r.component_nm == "ardp-connector"
                    )
                )
            ), f"실패 콜백이 안 왔다: {_summary(settings, job)}"
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    with connect(settings.pg_dsn) as conn:
        attempts = Transitions(conn).attempts(target.run_id)

    assert [a.attempt_seq for a in attempts] == [1, 2, 3], (
        f"시도가 행으로 안 남았다: {[(a.attempt_seq, a.status.value) for a in attempts]}"
    )
    assert all(a.status is RunStatus.FAILED for a in attempts), "한계에서 확정되지 않았다"
    assert all(a.status_msg for a in attempts), "사유가 시도마다 안 남았다"
    #: 확정 — 열린 시도가 더 없다. 4번째 행이 생겼다면 무한 재시도다.
    assert len(attempts) == settings.max_attempt_count
