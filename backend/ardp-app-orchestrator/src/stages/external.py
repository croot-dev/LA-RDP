"""단계 본문 — run 을 열고, 보내고, 만료를 회수

**엔진을 모름.** 평범한 함수라 배선을 걷어내도 그대로 호출 가능 (규칙 3의 실체).

    start_jobs()       RUNNING Job 의 REGISTERED run → REQUESTED (대기열 진입)
    run_submit(단계)   health 확인 → 컨테이너로. 안 닿으면 오래 못 나간 run 을 접음
    close_run(run)     run 1건이 terminal 이 된 뒤처리. 다음 단계를 열고 Job 을 닫는다
    run_sweep()        만료된 run 회수
    reopen_stage(단계) 끊긴 자리를 다시 연다 — 재실행 API 와 엔진 백필이 같이 부른다 (0003 §2.5)

- 폴링 없음. `RUNNING → COMPLETED` 는 콜백 담당 (`api.py`, :3071)
- 제출 «전» health 확인은 배치당 1회 (interface.md §2.1)
- **다음 run 을 여는 자리가 계보를 쓰는 자리다** (`open_next` → `link_inputs`).
  「이 run 다음은 어느 run 인가」는 추정이 아니라 그 트랜잭션의 행이다 (ddl/007)

⚠️ DB 를 건드림 → 스레드풀에 넣지 말 것. 연결·커서는 스레드 안전 아님.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .. import identity, uri
from ..adapters.component import (
    ComponentClient,
    ComponentUnreachable,
    Transient,
    budget,
)
from ..adapters.protocol import ExecuteRequest
from ..adapters.transitions import ModuleRef, Transitions, connect
from ..settings import OrchestratorSettings
from ..state import RUN_OPEN, JobStatus, Run, RunStatus, RunType
from ..storage import ObjectStore
from .runner import run_stage
from .table import (
    PIPELINE,
    POLICY,
    Stage,
    StageResult,
    first_stage,
    next_stage,
    stage_of,
)

#: 판 스냅샷이 의미 분석 run 폴더에 놓이는 이름 (interface.md `DC-IF-001`).
POLICY_FILENAME = "gov.json"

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
            #: Job 의 판을 지금 고정한다 (ddl/015). 의미 분석은 이 run 이 끝나야 나간다.
            _open_policy(repo, settings, job_id)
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

    - 단계 신원은 `(component_nm, module_nm)` 짝. 한 컴포넌트가 두 번 나올 수 있으므로
    - 설정을 읽고 연결을 여는 자리가 여기. 배선(`definitions.py`)은 호출만
    - `run_ref` 는 이 호출을 돌리는 엔진 실행 ID (`context.run_id`). 집는 행에
      `dispatch_engine_run_id` 로 남는다 — 우리 run 과 엔진 run 의 유일한 연결 (010)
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
            abandoned = abandon_unsent(repo, settings, module, cause=str(exc))
            return StageResult(
                stage=f"{stage.component_nm}/{stage.module_nm}",
                failed=abandoned,
                note=f"{exc} — 집지 않고 다음 주기",
            )

        #: `runs` 는 «선택» 필드. 실어 보내는 컴포넌트만 여기서 걸림.
        if report.opens(stage.module_nm) is False:
            #: 보내 봐야 전부 404 라 집지 않는다. 예외로 끝내면 run 에 아무것도 안 남아
            #: 재시도 한도도 시간 한도도 안 걸리고 30초마다 영원히 반복된다 — 주소가
            #: 대역(stub)을 가리키는 설정 오류가 그렇게 Job 을 끝내지 못했다.
            #: 닿지 않을 때와 같은 끝을 준다: `dispatch_timeout_minutes` 가 지나면 접는다.
            cause = (
                f"{stage.component_nm} 가 «{stage.module_nm}» 모듈을 열지 않는다 "
                f"(여는 것: {list(report.runs)}) — 주소(ARDP_*_URL)가 다른 컴포넌트를 "
                "가리키는지 확인"
            )
            abandoned = abandon_unsent(repo, settings, module, cause=cause)
            return StageResult(
                stage=f"{stage.component_nm}/{stage.module_nm}",
                failed=abandoned,
                note=f"{cause} — 집지 않고 다음 주기",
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
            _sender(repo, client, settings, stage, ObjectStore(settings)),
            module=module,
            limit=size,
            stale_claim_minutes=settings.stale_claim_minutes,
            max_attempt=settings.max_attempt_count,
            #: 제출 중 확정 실패도 콜백 실패와 같은 뒤처리를 지난다.
            on_closed=lambda run: close_run(repo, settings, run, completed=False),
            dispatch_engine_run_id=run_ref,
        )


def abandon_unsent(
    repo: Transitions, settings: OrchestratorSettings, module: ModuleRef, *, cause: str
) -> int:
    """담당에 닿지 않는 채로 오래 못 나간 run 을 접음. 접은 건수 반환.

    - **보낼 수 없을 때만 부른다** — health 가 실패했거나, 닿았지만 그 모듈을 열지 않을
      때. 닿는데 밀린 것은 적체지 고장이 아니다
    - 연결 거부 한 번은 `Transient` 라 시도로 안 센다. 그것만 있으면 컴포넌트가 영영
      안 뜰 때 run 이 `REQUESTED` 로, Job 이 `RUNNING` 으로 영원히 남고 화면은 폴링을
      멈추지 않는다. 그 끝을 횟수가 아니라 «시간»으로 둔다
    - 재시도하지 않는다(`permanent`). 다음 시도도 같은 주소로 같은 시간을 기다릴 뿐이다.
      되살리는 것은 재실행 API 다
    - 확정 실패는 다른 실패와 같은 뒤처리를 지난다 (`close_run`) — Job 이 닫힌다
    """
    runs = repo.unsent(
        module.module_id,
        timeout_minutes=settings.dispatch_timeout_minutes,
        stale_minutes=settings.stale_claim_minutes,
        limit=settings.chunk_size,
    )
    for run in runs:
        confirmed = repo.fail(
            run.run_id,
            status_msg=f"{settings.dispatch_timeout_minutes}분 동안 전송 못 함 — {cause}",
            max_attempt=settings.max_attempt_count,
            permanent=True,
            attempt_seq=run.attempt_seq,
        )
        if confirmed:
            close_run(repo, settings, run, completed=False)
        repo.commit()
    return len(runs)


def _sender(
    repo: Transitions,
    client: ComponentClient,
    settings: OrchestratorSettings,
    stage: Stage,
    store: ObjectStore,
):
    """`run_stage(work=…)` 에 넘길 물건. 결과는 보냈다(None) / 못 보냈다(예외) 2개뿐."""

    def work(batch: Sequence[Run]) -> Iterable[tuple[Run, None | Exception]]:
        #: 012 — 선점과 전송 사이에 사람이 보류를 걸었으면 그 건은 보내지 않는다.
        #: `Transient` 로 돌려주면 `run_stage` 가 선점만 풀고(`release`) 시도로 안 센다 —
        #: 보류는 고장이 아니다. 배치당 질의 한 번. 이것이 없으면 「보류」를 누른 뒤
        #: 최대 `stale_claim_minutes` 동안 그 Job 의 건이 계속 나간다 (0003 §4.2).
        held = repo.held_run_ids(batch)
        for run in batch:
            if run.run_id in held:
                yield run, Transient(f"{run.run_id}: 보류 중 — 보내지 않음")
                continue
            try:
                if stage.needs_policy:
                    _deliver_policy(repo, store, settings, run)
                token = identity.callback_token(
                    run.run_id, settings.callback_secret, run.attempt_seq
                )
                output_uri = uri.run_prefix(
                    settings.s3_bucket, run.job_id, run.component_id, run.run_id
                )
                input_uri = run.input_uri
                parameters = _parameters(repo, run)
                # DCE 호환: 문서는 폴더로, 의미 분석의 input_uri는 현재 run 폴더로 받는다.
                # 전송할 사본만 바꾼다. DB 입력 주소와 계보는 앞 단계의 실제 산출물을 유지한다.
                if stage.component == "dce":
                    parameters = {
                        **parameters,
                        "documents": [
                            {
                                **document,
                                "uri": (
                                    document["uri"]
                                    if document["uri"].endswith("/")
                                    else document["uri"].rsplit("/", 1)[0] + "/"
                                ),
                            }
                            for document in parameters["documents"]
                        ],
                    }
                    if stage.module_nm == "semantic_analysis":
                        input_uri = output_uri
                request = ExecuteRequest(
                    #: DCE 외에는 원래 입력 주소를 그대로 넘긴다 (ADR 0014).
                    input_uri=input_uri,
                    #: 산출물 위치를 우리가 정한다. 저장하지 않는다. `run_id` 로
                    #: 계산되므로 재시도해도 같은 자리이고, 두 번 써도 안전하다.
                    output_uri=output_uri,
                    #: 신원은 이 주소가 짐 — 경로의 `run_id` 와 쿼리의 토큰.
                    #: 토큰은 저장돼 있지 않다. 여기서도 검증에서도 «계산»한다.
                    #: `a=` 는 시도 번호다. 토큰이 그 시도에 묶이므로 시도 1 의 늦은
                    #: 콜백은 시도 2 를 옮기지 못한다 (identity.py · `settle`).
                    callback_url=(
                        f"{settings.orchestrator_callback_url.rstrip('/')}"
                        f"/callback/{run.run_id}?a={run.attempt_seq}&t={token}"
                    ),
                    parameters=parameters,
                )
                client.execute(request, run=run.module_nm or stage.module_nm)
            except Transient as exc:
                yield run, exc
                continue
            except Exception as exc:  # noqa: BLE001 — 값으로 돌려주는 것이 의도
                yield run, exc
                continue
            repo.mark_running(run.run_id, attempt_seq=run.attempt_seq)
            yield run, None

    return work


def _parameters(repo: Transitions, run: Run) -> dict:
    """run 실행 옵션 (interface.md §2.2). `job.parameters` 위에 접속 정보 참조를 얹는다.

    목적지로 보내는 단계(`Stage.to_destination`)만 목적지가 있어야 한다. 없으면 팩을
    만들어 놓고 안 보내게 된다. 그 판정은 `run.job_connection_id` 로 한다. 배리어가
    열 때 목적지 사본을 가리키게 해 두므로, 여기서 다시 조회할 이유가 없다.
    """
    job = repo.job(run.job_id)
    if job is None:
        raise ValueError(f"{run.run_id}: Job 이 없다")
    stage = stage_of(run.component_nm, run.module_nm)
    if stage is not None and stage.to_destination and run.job_connection_id is None:
        #: 여기까지 왔으면 `open_next` 가 이미 걸렀어야 함. 그래도 조용히 안 보냄.
        raise ValueError(
            f"{run.run_id}: {run.module_nm} 은 목적지로 보내는 단계인데 목적지 connection 이 없다"
        )
    #: 사용자 옵션은 해석하지 않고 전달만 한다. 안에 든 것은 남의 어휘다.
    parameters = dict(job.parameters)
    if run.job_connection_id is not None:
        #: 원천에 접속하는 커넥터 단계(CN-IF-002)와 목적지로 보내는 단계만 채워진다.
        #: 사용자 키와 겹치면 우리 값이 이긴다 — 어느 사본인지는 등록이 정한 것이다.
        parameters["job_connection_id"] = run.job_connection_id
    if stage is not None and stage.documents:
        parameters["documents"] = _documents(repo, run)
    return parameters


def _documents(repo: Transitions, run: Run) -> list[dict[str, str]]:
    """이 시도가 읽을 문서들 — `[{document_id, uri}]` (ddl/014).

    재료는 이 시도의 **입력 간선** 중 바로 앞 단계에서 온 것이다. 간선의 `input_uri` 가
    부모가 보고한 `output_uri` 이고, 부모를 거슬러 올라간 뿌리(수집 run)의 `run_id` 가
    `document_id` 다. 판 스냅샷에서 온 간선(`POLICY`)은 문서가 아니라 뺀다. 프리픽스를
    훑지 않는 이유 — 거기에는 실패하거나 재시도된 run 의 흔적도 있다.

    간선이 없으면 보내지 않는다. 빈 목록으로 보내면 컴포넌트는 할 일 없이 성공한다.
    """
    edges = [
        e
        for e in repo.run_edges(run.run_id)
        if e.child_run_id == run.run_id and e.child_attempt_seq == run.attempt_seq
    ]
    previous = _previous_stage(run)
    parents = {
        p.run_id
        for p in repo.runs_by_ids(run.job_id, [e.parent_run_id for e in edges])
        if (p.component_nm, p.module_nm) == (previous.component_nm, previous.module_nm)
    }
    edges = [e for e in edges if e.parent_run_id in parents]
    if not edges:
        raise ValueError(f"{run.run_id}: 입력 간선이 없다 — 읽을 문서를 정할 수 없다")
    root = _module_of(repo, first_stage())
    roots = repo.roots_of([e.parent_run_id for e in edges], root_module_id=root.module_id)
    return [
        {"document_id": roots[e.parent_run_id], "uri": e.input_uri}
        for e in sorted(edges, key=lambda e: roots[e.parent_run_id])
    ]


def _previous_stage(run: Run) -> Stage:
    """사슬에서 이 run 바로 앞 단계. 첫 단계나 사슬 밖 단계에는 «앞»이 없다."""
    for before, after in zip(PIPELINE, PIPELINE[1:], strict=False):
        if (after.component_nm, after.module_nm) == (run.component_nm, run.module_nm):
            return before
    raise ValueError(f"{run.run_id}: {run.component_nm}/{run.module_nm} 에는 앞 단계가 없다")


def _deliver_policy(
    repo: Transitions, store: ObjectStore, settings: OrchestratorSettings, run: Run
) -> None:
    """의미 분석을 보내기 «전»에 Job 의 판(gov.json)을 그 run 폴더에 놓는다 (ddl/015).

    - 판 스냅샷 run 이 없으면 연다 — 배포 전에 시작된 Job 이다. 이번 건은 보내지 않는다
    - 아직 열려 있으면 기다린다 (`Transient` — 선점만 풀고 시도로 안 센다)
    - 성공했으면 서버 쪽 복사로 놓고 간선을 쓴다 — 계보에 「이 분석은 이 판으로」가 남는다.
      같은 원본을 같은 자리에 다시 복사해도 결과가 같다
    - 실패·중단으로 끝났으면 판 없이 보낸다. 의미 분석은 gov.json 이 없으면 정책 없이 진행하고
      그렇다고 남긴다 (`DC-IF-001`). 스냅샷의 실패 사유는 그 run 에 있다
    """
    module = _module_of(repo, POLICY)
    snapshot = next(iter(repo.stage_runs(run.job_id, module.module_id)), None)
    if snapshot is None:
        _open_policy(repo, settings, run.job_id)
        raise Transient(f"{run.run_id}: Job 의 판 스냅샷이 없어 열었다 — 끝나면 보낸다")
    if snapshot.status in RUN_OPEN:
        raise Transient(f"{run.run_id}: 판 스냅샷 {snapshot.run_id} 가 아직 «{snapshot.status}»")
    if snapshot.status is not RunStatus.COMPLETED or not snapshot.output_uri:
        return
    target = uri.run_prefix(settings.s3_bucket, run.job_id, run.component_id, run.run_id)
    try:
        store.copy(snapshot.output_uri, target + POLICY_FILENAME)
    except Exception as exc:  # noqa: BLE001 — 스토리지 사정이다. 다음 주기에 다시 놓는다
        raise Transient(f"{run.run_id}: gov.json 을 놓지 못했다 — {exc}") from exc
    repo.link_inputs(run, [snapshot])


def _open_policy(repo: Transitions, settings: OrchestratorSettings, job_id: int) -> str | None:
    """Job 의 판 스냅샷 run 을 연다 — Job 당 1건. 입력은 Job 프리픽스(신원 재료일 뿐이다)."""
    return _open(
        repo,
        _module_of(repo, POLICY),
        POLICY,
        job_id=job_id,
        input_uri=uri.job_prefix(settings.s3_bucket, job_id),
    )


# ── ③ run 이 끝났다 — 콜백 · 회수 · 제출 실패가 부름 ─────────────────


def close_run(
    repo: Transitions, settings: OrchestratorSettings, run: Run, *, completed: bool
) -> None:
    """run 1건이 terminal 이 된 뒤처리. run 이 terminal 이 되는 모든 경로가 여기를 지난다.

    - 성공이면 다음 단계 run 을 연다 (`open_next`)
    - 실패 확정이면 그 뒤의 첫 배리어(`n-file`)를 시도한다. 실패한 run 은 산출물이 없어
      `1-file` 다음 단계를 열 수 없다. 배리어를 시도하는 이유는, Job 에서 마지막으로
      끝난 run 이 실패이면 배리어를 열 콜백이 없어 Job 이 다음 단계 없이 닫히기
      때문이다. 실패는 재시도로 늦게 끝나므로 그것이 정상 경로다. 바로 다음이 아니라
      «첫 배리어»인 이유 — 수집 run 이 마지막으로 실패할 수도 있다 (보류 · 느린 원천)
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
    """실패 확정된 run 뒤의 첫 배리어 판정을 시도한다. 배리어가 없으면 아무것도 안 한다."""
    stage = next_stage(run.component_nm, run.module_nm)
    while stage is not None and stage.run_type != RunType.N_FILE:
        stage = next_stage(stage.component_nm, stage.module_nm)
    if stage is None:
        return None
    return _open_barrier(repo, settings, run.job_id, stage, _module_of(repo, stage))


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
        return _open_barrier(repo, settings, run.job_id, stage, module)

    #: 다음 run 의 입력 = 앞 run 이 «실제로 쓴 위치». 봉투 없음.
    #: 부모는 방금 끝난 이 run 하나 — 1:1 이라도 간선은 행으로 남긴다.
    #: 문서도 이 run 에서 물려받는다. 판 스냅샷 간선은 나중에 붙으므로 섞이지 않는다 (017).
    return _open(
        repo,
        module,
        stage,
        job_id=run.job_id,
        input_uri=run.output_uri,
        parents=[run],
        doc_id=run.doc_id,
    )


def _open_barrier(
    repo: Transitions,
    settings: OrchestratorSettings,
    job_id: int,
    stage: Stage,
    module: ModuleRef,
) -> str | None:
    """`n-file` 단계 — Job 의 앞단계가 «전부» 끝나야 1건을 만듦 (`OR-204`).

    - `input_uri` 가 Job 당 하나(`job_prefix`)라 `run_id` 도 Job 당 하나 →
      중복은 `ON CONFLICT` 가 접음
    - **판정 «전»에 단계를 잠근다.** 안 잠그면 형제 콜백들이 서로의 미커밋 전이를
      못 보고 전원이 「아직 남았다」로 답해 **아무도 안 연다** (`lock_stage` 참고).
      잠금 열쇠는 바로 앞 단계다 — 어느 단계의 run 이 판정하든 같은 열쇠를 쥔다
    - **「다 끝났다」는 배리어보다 앞선 단계 «전부»에 열린 run 이 없다는 뜻이다.**
      바로 앞 단계만 보면, 수집이 보류·대기 중인 동안 추출이 잠깐 0건이 된 순간에
      일부만으로 배리어를 열거나(뒤에 끝난 문서는 `ON CONFLICT` 에 접혀 영영 빠진다)
      성공 0건으로 Job 을 FAILED 로 닫는다 (Job 137)
    """
    index = PIPELINE.index(stage)
    previous = PIPELINE[index - 1]
    previous_module = _module_of(repo, previous)
    repo.lock_stage(job_id, previous_module.module_id)
    upstream = [_module_of(repo, s).module_id for s in PIPELINE[:index]]
    if repo.open_in_modules(job_id, upstream) > 0:
        return None  # 아직 남음. 마지막으로 끝나는 run 이 이 자리를 맡음
    #: 자식의 «부모들» — 앞 단계에서 성공한 run 전부. 이것이 간선이 된다.
    parents = repo.completed_runs_in_stage(job_id, previous_module.module_id)
    if not parents:
        #: 앞 단계까지 살아남은 문서가 없다. 빈 프리픽스로 다음 단계를 여는 것은 뜻이 없고,
        #: 조용히 DONE 으로 닫는 것은 더 나쁘다. 사유를 남기고 닫는다.
        repo.abort_job(
            job_id,
            f"{previous.component_nm}/{previous.module_nm} 까지 성공한 run 이 없다"
            f" (앞 단계가 전부 실패) — {stage.module_nm} 을 열지 않는다",
        )
        return None

    #: 목적지로 보내는 단계(`to_destination`)만 접속 정보를 갖는다 — 목적지 사본이 그것이다.
    #: 나머지 배리어 단계는 우리 스토리지를 읽으므로 `None` 이고 그것이 정상이다.
    destination = repo.destination_of(job_id) if stage.to_destination else None
    if stage.to_destination and destination is None:
        #: **조용히 건너뛰지 않음** (`OR-203`). 팩을 만들어 놓고 안 보내면
        #: 화면은 `DONE` 인데 고객에게는 아무것도 안 간 상태가 됨.
        repo.abort_job(job_id, f"목적지 connection 이 없음 — {stage.module_nm} 을 시작할 수 없다")
        return None

    return _open(
        repo,
        module,
        stage,
        job_id=job_id,
        input_uri=_barrier_input(settings, job_id, stage, parents),
        job_connection_id=destination.job_connection_id if destination else None,
        parents=parents,
    )


def _barrier_input(
    settings: OrchestratorSettings, job_id: int, stage: Stage, parents: Sequence[Run]
) -> str:
    """`n-file` 단계의 입력 위치.

    목적지로 보내는 단계(`to_destination`)만 앞 단계가 **실제로 쓴** 번들 «파일»을 받고,
    나머지는 Job 프리픽스를 받음 — 개별 파일이 아니라 **Job 이 지금까지 쌓은 것 전부**이고,
    어느 파일을 읽을지는 그 컴포넌트가 정함 (`OR-204`). 어느 파일이 «실제로» 들어갔는지는
    간선이 말한다.

    번들 자리를 우리가 계산하지 않는 이유 — 봉인 단계가 다른 이름으로 썼으면
    계산한 자리는 비어 있고, 콜백이 준 `output_uri` 는 «실제로 여기에 썼다»다.
    """
    if stage.to_destination:
        (bundle,) = parents  # 봉인 단계는 Job 당 1건 — 둘이면 표가 바뀐 것이다
        return bundle.output_uri or uri.bundle_uri(settings.s3_bucket, job_id)
    if stage.documents:
        #: 앞 단계의 문서별 산출물을 모아 읽는 단계 — 그 컴포넌트의 프리픽스를 준다.
        #: 부모는 전부 같은 단계라 컴포넌트가 하나다. 무엇을 읽을지는 `documents` 가 정한다.
        (component_id,) = {parent.component_id for parent in parents}
        return uri.component_prefix(settings.s3_bucket, job_id, component_id)
    return uri.job_prefix(settings.s3_bucket, job_id)


def _open(
    repo: Transitions,
    module: ModuleRef,
    stage: Stage,
    *,
    job_id: int,
    input_uri: str,
    job_connection_id: int | None = None,
    parents: Sequence[Run] = (),
    doc_id: str | None = None,
) -> str | None:
    """run 1개를 «계산해서» 생성하고 부모 간선을 쓴다. 이미 있으면 `None`.

    `job_connection_id` 는 목적지로 보내는 단계만 채운다. `run_id` 재료이기도 해서,
    같은 프리픽스라도 목적지가 다르면 다른 run 이 된다. `doc_id` 는 1-file 단계만
    채운다 — 앞 run 의 값이다 (017).

    **간선은 행이 있든 없든 쓴다.** 배리어의 형제 콜백이 같은 자식을 두 번 «열면»
    두 번째는 행이 없지만(`ON CONFLICT`), 그 사이 성공으로 바뀐 부모가 있을 수 있다.
    간선도 `ON CONFLICT` 라 두 번 써도 한 벌이다.
    """
    rid = identity.run_id(job_id, module.module_id, job_connection_id, input_uri)
    created = repo.open_run(
        run_id=rid,
        job_id=job_id,
        module_id=module.module_id,
        run_type=stage.run_type,
        input_uri=input_uri,
        job_connection_id=job_connection_id,
        doc_id=doc_id,
    )
    if parents:
        child = repo.run(rid)
        if child is None:  # pragma: no cover — 방금 INSERT 했거나 이미 있던 행이다
            raise RuntimeError(f"{rid}: 열었는데 읽히지 않는다")
        repo.link_inputs(child, parents)
    return rid if created else None


def _module_of(repo: Transitions, stage: Stage) -> ModuleRef:
    """표의 이름 짝 → 카탈로그 한 줄. 없으면 시끄럽게 멈춤 — 조용히 안 넘어감."""
    module = repo.module(stage.component_nm, stage.module_nm)
    if module is None:
        raise ValueError(
            f"카탈로그에 없는 단계: {stage.component_nm}/{stage.module_nm} — "
            "`python -m src migrate` 를 돌린다"
        )
    return module


# ── ④ 만료 회수 ─────────────────────────────────────────────────────


# ── ④ 재개 — 끊긴 자리를 다시 연다 (재실행 API · 엔진 백필) ─────────────────


@dataclass(frozen=True, slots=True)
class Reopened:
    """`reopen_stage` 가 한 일의 수. 셋은 서로 겹치지 않는다."""

    #: `FAILED` → 새 시도 `REQUESTED`.
    reopened: int = 0
    #: 앞 단계는 끝났는데 자식이 없던 자리를 새로 열었다.
    opened: int = 0
    #: `COMPLETED` · 열린 시도가 있는 run — 손대지 않았다.
    skipped: int = 0
    #: 재개한 run 이 그 단계의 보류에 걸려 있어 열렸어도 집히지 않는다.
    held: bool = False

    @property
    def touched(self) -> int:
        return self.reopened + self.opened


def reopen_stage(
    repo: Transitions,
    settings: OrchestratorSettings,
    job_id: int,
    stage: Stage,
    *,
    backfill_engine_run_id: str | None = None,
    reopened_by: str | None = None,
) -> Reopened:
    """단계 하나의 «끊긴 자리»를 다시 연다. **커밋하지 않는다** — 호출자가 한다.

    - 빠진 run 을 열고(`_open_missing`), `FAILED` run 에 새 시도를 준다(`retry_failed`),
      하나라도 열었으면 Job 을 다시 연다(`resume_job`) — `settle_job` 이 나중에 닫을 수 있게
    - 성공한 run 은 다시 계산하지 않는다 — 재계산은 새 Job 이다 (ddl/009)
    - `ABORTED` 는 되살리지 않는다 — 「취소는 되돌리지 않는다」. `ValueError`
    - `DRAFT` · `CANCELED` Job 도 `ValueError` — 시작은 `POST /jobs/{id}/start`
    - 누가 열었나는 둘 중 하나다: 엔진 백필이면 `backfill_engine_run_id`,
      재실행 API 면 `reopened_by`
    """
    job = repo.job(job_id)
    if job is None:
        raise ValueError(f"모르는 Job: {job_id}")
    if job.status in (JobStatus.DRAFT, JobStatus.CANCELED):
        raise ValueError(
            f"Job {job_id} 은 {job.status.value} 다 — 시작은 POST /jobs/{job_id}/start,"
            " 취소는 되돌리지 않는다"
        )
    module = _module_of(repo, stage)
    runs = repo.stage_runs(job_id, module.module_id)
    if any(r.status is RunStatus.ABORTED for r in runs):
        raise ValueError(
            f"Job {job_id} 의 {stage.module_nm} 에 ABORTED run 이 있다 — "
            "접은 Job 은 새 Job 으로 돈다"
        )

    opened = _open_missing(repo, settings, job_id, stage, runs)
    reopened = skipped = 0
    for run in repo.stage_runs(job_id, module.module_id):
        if run.status is RunStatus.FAILED and repo.retry_failed(
            run,
            retry_budget=settings.max_attempt_count,
            backfill_engine_run_id=backfill_engine_run_id,
            reopened_by=reopened_by,
        ):
            reopened += 1
        else:
            skipped += 1
    if opened or reopened:
        #: 열어 둔 것이 있으면 Job 도 열어야 `settle_job` 이 나중에 닫을 수 있다.
        repo.resume_job(job_id)
    held = bool(opened or reopened) and any(
        h.module_id is None or h.module_id == module.module_id for h in repo.holds(job_id)
    )
    return Reopened(reopened=reopened, opened=opened, skipped=skipped, held=held)


def _open_missing(
    repo: Transitions, settings: OrchestratorSettings, job_id: int, stage: Stage, runs: list[Run]
) -> int:
    """앞 단계는 끝났는데 이 단계에 자식이 없는 부모가 있으면 콜백이 하던 그대로 연다.

    1단계는 부모가 없다 — 대상은 등록이 만들었고, 없으면 그 Job 은 대상이 0건이다.
    """
    if stage == PIPELINE[0]:
        return 0
    previous = PIPELINE[PIPELINE.index(stage) - 1]
    parents = repo.completed_runs_in_stage(job_id, _module_of(repo, previous).module_id)
    if not parents:
        return 0
    if stage.run_type == RunType.N_FILE:
        #: 배리어는 부모 중 하나가 판정을 대표한다 — 나머지는 `ON CONFLICT` 로 접힌다.
        return 0 if runs else int(open_next(repo, settings, parents[0]) is not None)
    fed = {r.input_uri for r in runs}
    return sum(
        1
        for parent in parents
        if parent.output_uri not in fed and open_next(repo, settings, parent) is not None
    )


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
                run.run_id,
                status_msg=reason,
                max_attempt=settings.max_attempt_count,
                attempt_seq=run.attempt_seq,
            )
            if confirmed:
                close_run(repo, settings, run, completed=False)
            repo.commit()
            swept += 1
    return swept


# ── 도우미 ──────────────────────────────────────────────────────────


def has_work(component_nm: str, module_nm: str) -> bool:
    """그 단계에 지금 보낼 것이 있는가 — 센서가 이것만 보고 런을 띄움.

    빈 대기열에도, 컴포넌트가 in-flight 상한까지 처리 중일 때도 런을 띄우지 않음.
    틱마다 빈 런이 쌓이면 런 이력이 잡음으로 차고 「무엇이 실제로 돌았나」를 못 읽게 됨.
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
        #: 컴포넌트가 상한까지 처리 중이면 띄워 봐야 0건을 집고 끝난다 — 빈 런.
        #: `run_submit` 이 집을 건수를 정하는 계산과 같다.
        if not budget(
            limit=settings.limit_for(stage.component),
            in_flight=repo.open_count(module.module_id),
            chunk_size=settings.chunk_size,
        ):
            return False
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
    "abandon_unsent",
    "close_run",
    "has_jobs_to_start",
    "has_work",
    "open_next",
    "run_submit",
    "Reopened",
    "reopen_stage",
    "run_sweep",
    "start_jobs",
]
