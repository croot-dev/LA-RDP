"""단계 본문 — run 을 만들고, 보내고, 만료를 회수

**엔진을 모름.** 평범한 함수라 배선을 걷어내도 그대로 호출 가능 (규칙 3).

    start_jobs()       시작 안 된 Job → 1단계 run    open_next(run)  다음 단계 run 생성
    plan_job(job_id)   대상 원장 → run 들            run_sweep()     만료된 run 회수
    run_submit(단계)   health 확인 → 컨테이너로

- 폴링 없음. `RUNNING → COMPLETED` 는 콜백 담당 (`api.py`, :3071)
- 제출 «전» health 확인은 배치당 1회 (interface.md §2.1)

⚠️ DB 를 건드림 → 스레드풀에 넣지 말 것. 연결·커서는 스레드 안전 아님.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from ardp.app.orchestrator import identity, uri
from ardp.app.orchestrator.adapters.component import (
    ComponentClient,
    ComponentUnreachable,
    Transient,
    budget,
)
from ardp.app.orchestrator.adapters.protocol import ExecuteRequest
from ardp.app.orchestrator.adapters.transitions import Transitions, connect
from ardp.app.orchestrator.settings import OrchestratorSettings
from ardp.app.orchestrator.stages.runner import run_stage
from ardp.app.orchestrator.stages.table import (
    Stage,
    StageResult,
    first_stage,
    next_stage,
    stage_of,
)
from ardp.app.orchestrator.state import (
    EventStatus,
    PipelineRun,
    RunEvent,
    RunTarget,
    RunType,
)

# ── ① Job 시작 ──────────────────────────────────────────────────────


def start_jobs() -> int:
    """시작 안 된 Job 들을 훑어 1단계 run 생성. 만든 run 수 반환.

    - 대상: `job.status = RUNNING` 인데 `pipeline_run` 이 0건
    - **대상이 0건인 Job 은 시끄럽게 닫음** (`OR-103`). 안 닫으면 `jobs_to_plan` 의
      영구 후보로 남아 센서가 30초마다 빈 런을 띄움
    """
    settings = OrchestratorSettings()
    made = 0
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        for job_id in repo.jobs_to_plan(limit=settings.chunk_size):
            opened = plan_job(repo, settings, job_id)
            if opened == 0:
                #: 사용자가 대상 없이 「시작」을 누름. 성공도 실패도 아니지만
                #: 열어 둘 이유가 없음 — 사유는 `job.error` 에 남음.
                repo.abort_job(job_id, "대상 파일이 없음 — job_file 이 0건")
                repo.commit()
            made += opened
    return made


def plan_job(repo: Transitions, settings: OrchestratorSettings, job_id: int) -> int:
    """대상 원장(`job_file`)을 읽어 **1단계 run 들** 생성. 만든 수 반환.

    - **두 번 불러도 안전.** `run_id` 가 결정론적이라 두 번째 INSERT 는
      `ON CONFLICT DO NOTHING` 으로 통과
    - 「파일 행을 만든다」가 아니라 「run 을 만든다」. 파일은 상태를 안 가짐
    """
    stage = first_stage()
    made = 0
    for job_file in repo.job_files(job_id):
        #: 1단계는 `1-file` — 대상이 하나이므로 묶음 안의 자리도 0 하나.
        target = RunTarget(run_id="", member_no=0, target_uri=job_file.source_uri)
        if _open(
            repo,
            settings,
            stage=stage,
            job_id=job_id,
            ordinal=job_file.ordinal,
            input_uri=job_file.source_uri,
            targets=[target],
        ):
            made += 1
    repo.commit()
    return made


# ── ② 보내기 ────────────────────────────────────────────────────────


def run_submit(component_id: str, run: str, *, run_ref: str) -> StageResult:
    """그 단계 대기열을 집어 컨테이너로 전송.

    - 단계 신원은 `(component_id, run)` 짝. `ardp-connector` 가 두 번 나오므로
    - 설정을 읽고 연결을 여는 자리가 여기. 배선(`definitions.py`)은 호출만
    """
    stage = stage_of(component_id, run)
    if stage is None:
        raise ValueError(f"표에 없는 단계: {component_id}/{run} — stages/table.py 의 PIPELINE 확인")

    settings = OrchestratorSettings()
    url = _component_url(settings, stage)
    with connect(settings.pg_dsn) as conn, ComponentClient(url) as client:
        repo = Transitions(conn)

        #: **보내기 전에 health 를 본다** (interface.md §2.1). 배치당 1회.
        #: 200 이 아니면 아무것도 집지 않고 돌아감 — 집어서 되돌리는 것보다 쌈.
        try:
            report = client.health()
        except ComponentUnreachable as exc:
            return StageResult(
                stage=f"{stage.component_id}/{stage.run}",
                note=f"{exc} — 집지 않고 다음 주기",
            )

        #: `runs` 는 «선택» 필드. 실어 보내는 컴포넌트만 여기서 걸림.
        if report.opens(stage.run) is False:
            #: 조용히 넘기지 않음. 표가 없는 모듈을 가리키는 중이고 보내 봐야 전부 404.
            raise ValueError(
                f"{stage.component_id} 가 «{stage.run}» 모듈을 열지 않는다 "
                f"(여는 것: {list(report.runs)}) — stages/table.py 의 Stage.run 확인"
            )

        #: **컴포넌트가 처리 중인 만큼 덜 보냄.** `RUNNING` 인 run 수가 곧 in-flight.
        size = budget(
            limit=settings.limit_for(stage.component),
            in_flight=repo.open_count(stage.component_id),
            chunk_size=settings.chunk_size,
        )
        return run_stage(
            stage,
            repo,
            _sender(repo, client, settings, stage, run_ref),
            run_ref=run_ref,
            limit=size,
            stale_claim_minutes=settings.stale_claim_minutes,
            max_attempt=settings.max_attempt_count,
        )


def _sender(
    repo: Transitions,
    client: ComponentClient,
    settings: OrchestratorSettings,
    stage: Stage,
    run_ref: str,
):
    """`run_stage(work=…)` 에 넘길 물건. 결과는 보냈다(None) / 못 보냈다(예외) 2개뿐."""

    def work(
        batch: Sequence[PipelineRun],
    ) -> Iterable[tuple[PipelineRun, None | Exception]]:
        for run in batch:
            try:
                request = ExecuteRequest(
                    #: 컨테이너에는 **HTTP 주소만.** `s3://` 는 우리 DB 안에서만.
                    input_uri=uri.to_http(run.input_uri, settings.s3_filer_url),
                    output_uri=uri.to_http(run.output_uri, settings.s3_filer_url),
                    #: 신원은 이 주소가 짐 — 경로의 `run_id` 와 쿼리의 토큰.
                    #: 컨테이너는 받은 문자열을 그대로 POST 할 뿐 규칙을 모름.
                    callback_url=(
                        f"{settings.orchestrator_callback_url.rstrip('/')}"
                        f"/callback/{run.run_id}?t={run.callback_token}"
                    ),
                    parameters=_parameters(repo, run),
                )
                #: 모듈 이름은 행에 적힌 것을 씀 — 표가 바뀌어도 이미 보낸 run 은
                #: 자기가 보내진 모듈로 재시도됨.
                client.execute(request, run=run.run or stage.run)
            except Transient as exc:
                yield run, exc
                continue
            except Exception as exc:  # noqa: BLE001 — 값으로 돌려주는 것이 의도
                yield run, exc
                continue
            repo.mark_running(run.run_id, engine_run_ref=run_ref)
            yield run, None

    return work


def _parameters(repo: Transitions, run: PipelineRun) -> dict:
    """`run` 실행 옵션 (interface.md §2.2). `job.parameters` 를 그대로 넘김.

    `deliver` 만 목적지가 «있어야» 함 — 없으면 팩을 만들어 놓고 안 보내게 됨.
    """
    job = repo.job(run.job_id)
    if job is None:
        raise ValueError(f"{run.run_id}: Job 이 없다")
    if run.run == "deliver" and job.destination_connection_id is None:
        #: 여기까지 왔으면 `open_next` 가 이미 걸렀어야 함. 그래도 조용히 안 보냄.
        raise ValueError(f"{run.run_id}: deliver 인데 목적지 connection 이 없다")
    #: **해석하지 않고 전달만 한다.** 안에 든 것은 «남의» 어휘다.
    return dict(job.parameters)


# ── ③ 다음 단계로 잇기 — 콜백이 부름 ────────────────────────────────


def open_next(repo: Transitions, settings: OrchestratorSettings, run: PipelineRun) -> str | None:
    """앞 run 이 끝남. 다음 단계 run 을 `REQUESTED` 로 생성.

    - **호출이 아니라 «행 생성».** 그 행을 누가 언제 집어가는지는 아무도 모름
    - **커밋 안 함** — 콜백의 전이와 «같은 트랜잭션».
      나뉘면 앞 run 은 끝났는데 다음 run 이 없는 자리가 생기고, 그 대상은 조용히 멈춤
    """
    stage = next_stage(run.component_id, run.run)
    if stage is None:
        return None  # 파이프라인 끝
    if not run.result_uri:
        raise ValueError(f"{run.run_id}: 성공인데 result_uri 없음 — 다음 입력을 못 정함")

    if stage.run_type == RunType.N_FILE:
        return _open_barrier(repo, settings, run, stage)

    return _open(
        repo,
        settings,
        stage=stage,
        job_id=run.job_id,
        #: **조회 없이 그대로 이어받음** (`OR-104`). 순번은 run 행에 적혀 있음.
        ordinal=run.ordinal,
        #: 다음 run 의 입력 = 앞 run 이 «실제로 쓴 위치». 봉투 없음.
        input_uri=run.result_uri,
        targets=repo.targets(run.run_id),
    )


def _open_barrier(
    repo: Transitions, settings: OrchestratorSettings, run: PipelineRun, stage: Stage
) -> str | None:
    """`n-file` 단계 — Job 의 앞단계가 «전부» 끝나야 1건을 만듦 (`OR-204`).

    - `ordinal=0` 이라 `run_id` 가 Job 당 하나 → 중복은 `ON CONFLICT` 가 접음
    - **판정 «전»에 단계를 잠근다.** 안 잠그면 형제 콜백들이 서로의 미커밋 전이를
      못 보고 전원이 「아직 남았다」로 답해 **아무도 안 연다** (`lock_stage` 참고)
    - `input_uri` 는 개별 파일이 아니라 Job 프리픽스
    """
    repo.lock_stage(run.job_id, run.component_id, run.run)
    if repo.open_count_in_job(run.job_id, run.component_id, run.run) > 0:
        return None  # 아직 남음. 마지막 콜백이 이 자리를 맡음

    if stage.run == "deliver":
        job = repo.job(run.job_id)
        if job is None or job.destination_connection_id is None:
            #: **조용히 건너뛰지 않음** (`OR-203`). 팩을 만들어 놓고 안 보내면
            #: 화면은 `DONE` 인데 고객에게는 아무것도 안 간 상태가 됨.
            repo.abort_job(run.job_id, "목적지 connection 이 없음 — deliver 를 시작할 수 없다")
            return None

    return _open(
        repo,
        settings,
        stage=stage,
        job_id=run.job_id,
        ordinal=0,
        input_uri=_barrier_input(settings, run, stage),
        targets=repo.completed_targets(run.job_id, run.component_id, run.run),
    )


def _barrier_input(settings: OrchestratorSettings, run: PipelineRun, stage: Stage) -> str:
    """`n-file` 단계의 입력 위치.

    `deliver` 만 packager 가 낸 번들 «파일»을 받고, 나머지는 Job 프리픽스를 받음.
    """
    if stage.run == "deliver":
        return uri.bundle_uri(settings.s3_bucket, run.job_id)
    return uri.job_prefix(settings.s3_bucket, run.job_id)


def _open(
    repo: Transitions,
    settings: OrchestratorSettings,
    *,
    stage: Stage,
    job_id: int,
    ordinal: int,
    input_uri: str,
    targets: list[RunTarget],
) -> str | None:
    """run 1개를 «계산해서» 생성. 이미 있으면 `None`."""
    rid = identity.run_id(job_id, stage.component_id, stage.run, ordinal)
    created = repo.open_run(
        run_id=rid,
        job_id=job_id,
        component_id=stage.component_id,
        run=stage.run,
        run_type=stage.run_type,
        sequence_no=stage.sequence_no,
        ordinal=ordinal,
        callback_token=identity.callback_token(rid, settings.callback_secret),
        input_uri=input_uri,
        #: **산출물 위치를 «우리가» 정함.** `run_id` 가 결정론적이라 재시도해도
        #: 같은 자리 → 「두 번 써도 안전」이 성립.
        output_uri=uri.run_prefix(settings.s3_bucket, job_id, stage.component_id, rid),
        targets=[
            RunTarget(
                run_id=rid,
                member_no=t.member_no,
                target_uri=t.target_uri,
                locator=t.locator,
            )
            for t in targets
        ],
    )
    return rid if created else None


# ── ④ 만료 회수 ─────────────────────────────────────────────────────


def run_sweep() -> int:
    """만료된 run 회수. 되돌린 건수 반환.

    - **콜백 유실을 되돌리는 유일한 장치.** 폴링이 없으므로 이게 안 돌면 그 대상은 영원히 멈춤
    - 그리고 그 멈춤은 조용함(화면은 멀쩡). 그래서 「살아 있는 run 수」가 관측 대상
    - **재제출 안 함.** `fail()` 이 한계 안이면 `REQUESTED` 로 되돌리고 그게 곧 제출 대기열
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
            confirmed = repo.fail(run.run_id, error=reason, max_attempt=settings.max_attempt_count)
            if confirmed:
                repo.record(
                    RunEvent(
                        run_id=run.run_id,
                        status=EventStatus.FAILED,
                        attempt=run.attempt,
                        error=reason,
                    )
                )
                #: **run 이 terminal 이 되는 네 경로 중 하나** (`OR-101`).
                repo.settle_job(run.job_id)
            repo.commit()
            swept += 1
    return swept


# ── 도우미 ──────────────────────────────────────────────────────────


def has_work(component_id: str, run: str) -> bool:
    """그 단계 대기열이 비지 않았는가 — 센서가 이것만 보고 런을 띄움.

    빈 대기열에 런을 띄우지 않음. 30초마다 빈 런이 쌓이면 런 이력이 잡음으로 차고
    「무엇이 실제로 돌았나」를 못 읽게 됨.
    """
    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        return Transitions(conn).pending(component_id, run)


def has_jobs_to_start() -> bool:
    """시작 안 된 Job 이 있는가 — `activate_jobs` 센서용."""
    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        return bool(Transitions(conn).jobs_to_plan(limit=1))


def _component_url(settings: OrchestratorSettings, stage: Stage) -> str:
    """담당 컴포넌트 주소. 없으면 시끄럽게 멈춤 — 조용히 안 넘어감."""
    url = settings.component_url(stage.component)
    if not url:
        raise ValueError(
            f"{stage.component_id}/{stage.run} 의 담당({stage.component}) 주소 없음 — "
            f"`.env` 의 ARDP_{stage.component.upper()}_URL 을 채운다"
        )
    return url


__all__ = [
    "has_jobs_to_start",
    "has_work",
    "open_next",
    "plan_job",
    "run_submit",
    "run_sweep",
    "start_jobs",
]
