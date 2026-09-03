"""단계 본문 — run 을 열고, 보내고, 만료를 회수

**엔진을 모름.** 평범한 함수라 배선을 걷어내도 그대로 호출 가능 (규칙 3의 실체).

    start_jobs()       RUNNING Job 의 REGISTERED run → REQUESTED (대기열 진입)
    run_submit(단계)   health 확인 → 컨테이너로
    close_run(run)     run 1건이 terminal 이 된 뒤처리. 다음 단계를 열고 Job 을 닫는다
    run_sweep()        만료된 run 회수

- 폴링 없음. `RUNNING → COMPLETED` 는 콜백 담당 (`api.py`, :3071)
- 제출 «전» health 확인은 배치당 1회 (interface.md §2.1)

⚠️ DB 를 건드림 → 스레드풀에 넣지 말 것. 연결·커서는 스레드 안전 아님.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from orchestrator import identity, uri
from orchestrator.adapters.component import (
    ComponentClient,
    ComponentUnreachable,
    Transient,
    budget,
)
from orchestrator.adapters.protocol import ExecuteRequest
from orchestrator.adapters.transitions import ModuleRef, Transitions, connect
from orchestrator.settings import OrchestratorSettings
from orchestrator.stages.runner import run_stage
from orchestrator.stages.table import (
    Stage,
    StageResult,
    next_stage,
    stage_of,
)
from orchestrator.state import Run, RunType

# ── ① Job 시작 ──────────────────────────────────────────────────────


def start_jobs() -> int:
    """시작 안 된 Job 들을 대기열에 올림. 옮긴 run 수 반환.

    - 대상: `job.status = RUNNING` 인데 `REGISTERED` run 이 남은 Job.
      Job 생성 때 1단계 run 이 이미 `REGISTERED` 로 등록돼 있다 — **그 행들이
      대상 목록이다.** 여기서는 상태만 `REQUESTED` 로 옮긴다
    - **run 이 0건인 RUNNING Job 은 시끄럽게 닫음** (`OR-103`). 안 닫으면
      영구 후보로 남아 센서가 30초마다 빈 런을 띄움
    """
    settings = OrchestratorSettings()
    moved = 0
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        for job_id in repo.jobs_to_activate(limit=settings.chunk_size):
            moved += repo.activate(job_id)
            repo.commit()
        for job_id in repo.jobs_without_runs(limit=settings.chunk_size):
            #: 사용자가 대상 없이 「시작」을 누름. 성공도 실패도 아니지만
            #: 열어 둘 이유가 없음 — 사유는 `job.status_msg` 에 남음.
            repo.abort_job(job_id, "대상 파일이 없음 — 등록된 run 이 0건")
            repo.commit()
    return moved


# ── ② 보내기 ────────────────────────────────────────────────────────


def run_submit(component_nm: str, module_nm: str, *, run_ref: str) -> StageResult:
    """그 단계 대기열을 집어 컨테이너로 전송.

    - 단계 신원은 `(component_nm, module_nm)` 짝. `ardp-connector` 가 두 번 나오므로
    - 설정을 읽고 연결을 여는 자리가 여기. 배선(`definitions.py`)은 호출만
    """
    stage = stage_of(component_nm, module_nm)
    if stage is None:
        raise ValueError(
            f"표에 없는 단계: {component_nm}/{module_nm} — stages/table.py 의 PIPELINE 확인"
        )

    settings = OrchestratorSettings()
    url = _component_url(settings, stage)
    with connect(settings.pg_dsn) as conn, ComponentClient(url) as client:
        repo = Transitions(conn)
        module = _module_of(repo, stage)

        #: **보내기 전에 health 를 본다** (interface.md §2.1). 배치당 1회.
        #: 200 이 아니면 아무것도 집지 않고 돌아감 — 집어서 되돌리는 것보다 쌈.
        try:
            report = client.health()
        except ComponentUnreachable as exc:
            return StageResult(
                stage=f"{stage.component_nm}/{stage.module_nm}",
                note=f"{exc} — 집지 않고 다음 주기",
            )

        #: `runs` 는 «선택» 필드. 실어 보내는 컴포넌트만 여기서 걸림.
        if report.opens(stage.module_nm) is False:
            #: 조용히 넘기지 않음. 표가 없는 모듈을 가리키는 중이고 보내 봐야 전부 404.
            raise ValueError(
                f"{stage.component_nm} 가 «{stage.module_nm}» 모듈을 열지 않는다 "
                f"(여는 것: {list(report.runs)}) — stages/table.py 의 Stage.module_nm 확인"
            )
        repo.note_component_version(module.component_id, report.component_version)

        #: **컴포넌트가 처리 중인 만큼 덜 보냄.** `RUNNING` 인 run 수가 곧 in-flight.
        size = budget(
            limit=settings.limit_for(stage.component),
            in_flight=repo.open_count(module.module_id),
            chunk_size=settings.chunk_size,
        )
        return run_stage(
            stage,
            repo,
            _sender(repo, client, settings, stage),
            module=module,
            limit=size,
            stale_claim_minutes=settings.stale_claim_minutes,
            max_attempt=settings.max_attempt_count,
            #: 제출 중 확정 실패도 콜백 실패와 같은 뒤처리를 지난다.
            on_closed=lambda run: close_run(repo, settings, run, completed=False),
        )


def _sender(
    repo: Transitions,
    client: ComponentClient,
    settings: OrchestratorSettings,
    stage: Stage,
):
    """`run_stage(work=…)` 에 넘길 물건. 결과는 보냈다(None) / 못 보냈다(예외) 2개뿐."""

    def work(batch: Sequence[Run]) -> Iterable[tuple[Run, None | Exception]]:
        for run in batch:
            try:
                request = ExecuteRequest(
                    input_uri=_container_uri(run.input_uri, settings),
                    #: **산출물 위치를 «우리가» 정함.** 저장하지 않는다 — `run_id` 로
                    #: 계산되므로 (규칙 ②). 재시도해도 같은 자리 → 「두 번 써도 안전」.
                    output_uri=uri.to_http(
                        uri.run_prefix(
                            settings.s3_bucket, run.job_id, run.component_id, run.run_id
                        ),
                        settings.s3_filer_url,
                    ),
                    #: 신원은 이 주소가 짐 — 경로의 `run_id` 와 쿼리의 토큰.
                    #: 토큰은 저장돼 있지 않다. 여기서도 검증에서도 «계산»한다.
                    callback_url=(
                        f"{settings.orchestrator_callback_url.rstrip('/')}"
                        f"/callback/{run.run_id}"
                        f"?t={identity.callback_token(run.run_id, settings.callback_secret)}"
                    ),
                    parameters=_parameters(repo, run),
                )
                client.execute(request, run=run.module_nm or stage.module_nm)
            except Transient as exc:
                yield run, exc
                continue
            except Exception as exc:  # noqa: BLE001 — 값으로 돌려주는 것이 의도
                yield run, exc
                continue
            repo.mark_running(run.run_id)
            yield run, None

    return work


def _container_uri(value: str, settings: OrchestratorSettings) -> str:
    """컨테이너에 넘길 입력 주소.

    - 우리 스토리지(`s3://`)면 HTTP 로 편다 — 컨테이너는 SDK 도 자격증명도 없다
    - 그 밖(`nas://` 등 connection 어휘)이면 **그대로** 넘긴다 — 원천 위치는
      그 connection 을 소유한 담당(connector)만 해석할 수 있다 (ADR 0014)
    """
    return uri.to_http(value, settings.s3_filer_url) if value.startswith("s3://") else value


def _parameters(repo: Transitions, run: Run) -> dict:
    """run 실행 옵션 (interface.md §2.2). `job.parameters` 위에 접속 정보 참조를 얹는다.

    `deliver` 만 목적지가 있어야 한다. 없으면 팩을 만들어 놓고 안 보내게 된다.
    그 판정은 `run.job_connection_id` 로 한다. 배리어가 열 때 목적지 사본을
    가리키게 해 두므로, 여기서 다시 조회할 이유가 없다.
    """
    job = repo.job(run.job_id)
    if job is None:
        raise ValueError(f"{run.run_id}: Job 이 없다")
    if run.module_nm == "deliver" and run.job_connection_id is None:
        #: 여기까지 왔으면 `open_next` 가 이미 걸렀어야 함. 그래도 조용히 안 보냄.
        raise ValueError(f"{run.run_id}: deliver 인데 목적지 connection 이 없다")
    #: 사용자 옵션은 해석하지 않고 전달만 한다. 안에 든 것은 남의 어휘다.
    parameters = dict(job.parameters)
    if run.job_connection_id is not None:
        #: 커넥터 단계만 채워진다 (CN-IF-002). 사용자 키와 겹치면 우리 값이 이긴다.
        #: 어느 사본으로 접속할지는 사용자가 아니라 등록이 정한 것이다.
        parameters["job_connection_id"] = run.job_connection_id
    return parameters


# ── ③ run 이 끝났다 — 콜백 · 회수 · 제출 실패가 부름 ─────────────────


def close_run(
    repo: Transitions, settings: OrchestratorSettings, run: Run, *, completed: bool
) -> None:
    """run 1건이 terminal 이 된 뒤처리. run 이 terminal 이 되는 모든 경로가 여기를 지난다.

    - 성공이면 다음 단계 run 을 연다 (`open_next`)
    - 실패 확정이면 다음 단계가 배리어(`n-file`)일 때만 그것을 시도한다. 실패한 run 은
      산출물이 없어 `1-file` 다음 단계를 열 수 없다. 배리어를 시도하는 이유는,
      형제 중 마지막으로 끝난 run 이 실패이면 배리어를 열 콜백이 없어 Job 이 다음
      단계 없이 닫히기 때문이다. 실패는 재시도로 늦게 끝나므로 그것이 정상 경로다
    - 마지막에 Job 을 닫는다. 조건부 UPDATE 라 열린 run 이 남아 있으면 0행이다
    - 커밋 안 함. 호출자의 트랜잭션에 실린다
    """
    if completed:
        open_next(repo, settings, run)
    else:
        _open_barrier_after_failure(repo, settings, run)
    #: run 이 terminal 이 되는 경로 전부가 여기서 Job 을 닫는다 (`OR-101`).
    repo.settle_job(run.job_id)


def _open_barrier_after_failure(
    repo: Transitions, settings: OrchestratorSettings, run: Run
) -> str | None:
    """실패 확정된 run 의 다음 단계가 배리어이면 그 판정을 시도한다. 아니면 아무것도 안 한다."""
    stage = next_stage(run.component_nm, run.module_nm)
    if stage is None or stage.run_type != RunType.N_FILE:
        return None
    return _open_barrier(repo, settings, run, stage, _module_of(repo, stage))


def open_next(repo: Transitions, settings: OrchestratorSettings, run: Run) -> str | None:
    """앞 run 이 끝남. 다음 단계 run 을 `REQUESTED` 로 생성.

    - **호출이 아니라 «행 생성».** 그 행을 누가 언제 집어가는지는 아무도 모름
    - **커밋 안 함** — 콜백의 전이와 «같은 트랜잭션».
      나뉘면 앞 run 은 끝났는데 다음 run 이 없는 자리가 생기고, 그 대상은 조용히 멈춤
    """
    stage = next_stage(run.component_nm, run.module_nm)
    if stage is None:
        return None  # 파이프라인 끝
    if not run.output_uri:
        raise ValueError(f"{run.run_id}: 성공인데 output_uri 없음 — 다음 입력을 못 정함")

    module = _module_of(repo, stage)
    if stage.run_type == RunType.N_FILE:
        return _open_barrier(repo, settings, run, stage, module)

    #: 다음 run 의 입력 = 앞 run 이 «실제로 쓴 위치». 봉투 없음.
    return _open(repo, module, stage, job_id=run.job_id, input_uri=run.output_uri)


def _open_barrier(
    repo: Transitions,
    settings: OrchestratorSettings,
    run: Run,
    stage: Stage,
    module: ModuleRef,
) -> str | None:
    """`n-file` 단계 — Job 의 앞단계가 «전부» 끝나야 1건을 만듦 (`OR-204`).

    - `input_uri` 가 Job 당 하나(`job_prefix`)라 `run_id` 도 Job 당 하나 →
      중복은 `ON CONFLICT` 가 접음
    - **판정 «전»에 단계를 잠근다.** 안 잠그면 형제 콜백들이 서로의 미커밋 전이를
      못 보고 전원이 「아직 남았다」로 답해 **아무도 안 연다** (`lock_stage` 참고)
    """
    repo.lock_stage(run.job_id, run.module_id)
    if repo.open_in_stage(run.job_id, run.module_id) > 0:
        return None  # 아직 남음. 마지막으로 끝나는 run 이 이 자리를 맡음
    if repo.completed_in_stage(run.job_id, run.module_id) == 0:
        #: 앞 단계가 전부 실패했다. 빈 프리픽스로 다음 단계를 여는 것은 뜻이 없고,
        #: 조용히 DONE 으로 닫는 것은 더 나쁘다. 사유를 남기고 닫는다.
        repo.abort_job(
            run.job_id,
            f"{run.component_nm}/{run.module_nm} 의 run 이 전부 실패해 다음 단계를 열지 않는다",
        )
        return None

    #: `deliver` 만 접속 정보를 갖는다 — 목적지 사본이 그것이다.
    #: 나머지 배리어 단계는 우리 스토리지를 읽으므로 `None` 이고 그것이 정상이다.
    destination = repo.destination_of(run.job_id) if stage.module_nm == "deliver" else None
    if stage.module_nm == "deliver" and destination is None:
        #: **조용히 건너뛰지 않음** (`OR-203`). 팩을 만들어 놓고 안 보내면
        #: 화면은 `DONE` 인데 고객에게는 아무것도 안 간 상태가 됨.
        repo.abort_job(run.job_id, "목적지 connection 이 없음 — deliver 를 시작할 수 없다")
        return None

    return _open(
        repo,
        module,
        stage,
        job_id=run.job_id,
        input_uri=_barrier_input(settings, run.job_id, stage),
        job_connection_id=destination.job_connection_id if destination else None,
    )


def _barrier_input(settings: OrchestratorSettings, job_id: int, stage: Stage) -> str:
    """`n-file` 단계의 입력 위치.

    `deliver` 만 packager 가 낸 번들 «파일»을 받고, 나머지는 Job 프리픽스를 받음 —
    개별 파일이 아니라 **Job 이 지금까지 쌓은 것 전부**이고, 어느 파일을 읽을지는
    그 컴포넌트가 정함 (`OR-204`).
    """
    if stage.module_nm == "deliver":
        return uri.bundle_uri(settings.s3_bucket, job_id)
    return uri.job_prefix(settings.s3_bucket, job_id)


def _open(
    repo: Transitions,
    module: ModuleRef,
    stage: Stage,
    *,
    job_id: int,
    input_uri: str,
    job_connection_id: int | None = None,
) -> str | None:
    """run 1개를 «계산해서» 생성. 이미 있으면 `None`.

    `job_connection_id` 는 `deliver` 만 채운다. `run_id` 재료이기도 해서,
    같은 프리픽스라도 목적지가 다르면 다른 run 이 된다.
    """
    rid = identity.run_id(job_id, module.module_id, job_connection_id, input_uri)
    created = repo.open_run(
        run_id=rid,
        job_id=job_id,
        module_id=module.module_id,
        run_type=stage.run_type,
        input_uri=input_uri,
        job_connection_id=job_connection_id,
    )
    return rid if created else None


def _module_of(repo: Transitions, stage: Stage) -> ModuleRef:
    """표의 이름 짝 → 카탈로그 한 줄. 없으면 시끄럽게 멈춤 — 조용히 안 넘어감."""
    module = repo.module(stage.component_nm, stage.module_nm)
    if module is None:
        raise ValueError(
            f"카탈로그에 없는 단계: {stage.component_nm}/{stage.module_nm} — "
            "`python -m orchestrator migrate` 를 돌린다"
        )
    return module


# ── ④ 만료 회수 ─────────────────────────────────────────────────────


def run_sweep() -> int:
    """만료된 run 회수. 되돌린 건수 반환.

    - **콜백 유실을 되돌리는 유일한 장치.** 폴링이 없으므로 이게 안 돌면 그 대상은 영원히 멈춤
    - 그리고 그 멈춤은 조용함(화면은 멀쩡). 그래서 「살아 있는 run 수」가 관측 대상
    - **재제출 코드가 따로 없음.** `fail()` 이 한계 안이면 다음 시도 행을 INSERT
      하고, 그 행이 곧 제출 대기열
    - 타임아웃은 고장으로 카운트. 안 그러면 영원히 도는 run 이 영원히 되살아남
    """
    settings = OrchestratorSettings()
    swept = 0
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        for run in repo.expired(
            timeout_minutes=settings.execute_timeout_minutes, limit=settings.chunk_size
        ):
            reason = f"{settings.execute_timeout_minutes}분 동안 콜백 없음"
            confirmed = repo.fail(
                run.run_id, status_msg=reason, max_attempt=settings.max_attempt_count
            )
            if confirmed:
                close_run(repo, settings, run, completed=False)
            repo.commit()
            swept += 1
    return swept


# ── 도우미 ──────────────────────────────────────────────────────────


def has_work(component_nm: str, module_nm: str) -> bool:
    """그 단계 대기열이 비지 않았는가 — 센서가 이것만 보고 런을 띄움.

    빈 대기열에 런을 띄우지 않음. 30초마다 빈 런이 쌓이면 런 이력이 잡음으로 차고
    「무엇이 실제로 돌았나」를 못 읽게 됨.
    """
    stage = stage_of(component_nm, module_nm)
    if stage is None:
        return False
    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        module = repo.module(component_nm, module_nm)
        if module is None:
            return False  # 카탈로그가 아직 없음 — migrate 전. 런을 띄워 봐야 죽는다
        return repo.pending(module.module_id, stale_minutes=settings.stale_claim_minutes)


def has_jobs_to_start() -> bool:
    """시작 안 된 Job 이 있는가 — `activate_jobs` 센서용."""
    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        return bool(repo.jobs_to_activate(limit=1) or repo.jobs_without_runs(limit=1))


def _component_url(settings: OrchestratorSettings, stage: Stage) -> str:
    """담당 컴포넌트 주소. 없으면 시끄럽게 멈춤 — 조용히 안 넘어감."""
    url = settings.component_url(stage.component)
    if not url:
        raise ValueError(
            f"{stage.component_nm}/{stage.module_nm} 의 담당({stage.component}) 주소 없음 — "
            f"`.env` 의 ARDP_{stage.component.upper()}_URL 을 채운다"
        )
    return url


__all__ = [
    "close_run",
    "has_jobs_to_start",
    "has_work",
    "open_next",
    "run_submit",
    "run_sweep",
    "start_jobs",
]
