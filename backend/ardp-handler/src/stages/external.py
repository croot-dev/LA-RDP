"""단계 본문 — run 을 열고, 보내고, 만료를 회수

**엔진을 모름.** 평범한 함수라 배선을 걷어내도 그대로 호출 가능 (규칙 3의 실체).

    start_jobs()       RUNNING Job 의 REGISTERED run → REQUESTED (대기열 진입)
    run_submit(단계)   health 확인 → 컨테이너로. 안 닿으면 오래 못 나간 run 을 접음
    close_run(run)     run 1건이 terminal 이 된 뒤처리. 다음 단계를 열고 Job 을 닫는다
    run_sweep()        만료된 run 회수
    reopen_stage(단계) 끊긴 자리를 다시 연다 — 재실행 API 와 엔진 백필이 같이 부른다 (0003 §2.5)
    rerun_range(범위)  수행된 Job 의 from~to 칸을 이어서 다시 — 같은 run_id 새 시도 (0008 §3)
    set_standby(칸)    칸 standby — pass 는 기존 결과 채택, hold 는 검수 대기(STANDBY)
    approve · reject   검수 — STANDBY 를 큐로 보내거나(승인) 접는다(반려)

- 폴링 없음. `RUNNING → COMPLETED` 는 콜백 담당 (`api.py`, :3071)
- 제출 «전» health 확인은 배치당 1회 (interface.md §2.1)
- **다음 run 을 여는 자리가 계보를 쓰는 자리다** (`open_next` → `link_inputs`).
  「이 run 다음은 어느 run 인가」는 추정이 아니라 그 트랜잭션의 행이다 (ddl/007)

⚠️ DB 를 건드림 → 스레드풀에 넣지 말 것. 연결·커서는 스레드 안전 아님.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from .. import identity, uri
from ..adapters.component import (
    ComponentClient,
    ComponentUnreachable,
    Overloaded,
    Transient,
    budget,
)
from ..adapters.protocol import ExecuteRequest
from ..adapters.transitions import ModuleRef, Transitions, connect, passed_msg
from ..settings import OrchestratorSettings
from ..state import RUN_OPEN, RUN_TERMINAL, Job, JobStatus, Run, RunStatus, RunType
from ..storage import ObjectStore
from .runner import run_stage
from .table import (
    OWNED_PARAMETERS,
    PIPELINE,
    POLICY,
    PROPOSALS,
    REVIEW_STAGES,
    SIDE_STAGES,
    STANDBY_HOLD,
    STANDBY_PASS,
    Stage,
    StageResult,
    beyond,
    ends_range,
    first_stage,
    next_stage,
    reviewed_stage,
    screen_index,
    stage_of,
    stages_of,
    standby_kind,
)

#: 판 스냅샷이 의미 분석 run 폴더에 놓이는 이름 (interface.md `DC-IF-001`).
POLICY_FILENAME = "gov.json"
#: 의미 분석이 문서마다 산출물 옆에 남기는 제안 묶음 (interface.md `GV-IF-002`).
CANDIDATES_FILENAME = "candidates.json"
#: 제안 가져오기 run 폴더 안에서 묶음들이 놓이는 자리 — `{run 폴더}/candidates/{document_id}.json`.
CANDIDATES_DIR = "candidates/"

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
            in_flight=_in_flight(
                repo, stage, settings.timeout_for(stage.component, stage.module_nm)
            ),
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
            backoff_base_seconds=settings.retry_backoff_base_seconds,
            backoff_max_seconds=settings.retry_backoff_max_seconds,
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
        #: 019 — 선점 뒤 검수 대기 · 패스로 바뀐 건도 보내지 않는다. 그 행은 이미 REQUESTED 가
        #: 아니므로 `release` 가 0행이고, 시도로도 안 센다.
        moved = repo.not_requested(batch)
        #: 020 — 배치 중 첫 429 에서 멈춘다. 남은 건은 같은 지연으로 선점만 푼다 — 바쁜
        #: 컴포넌트에 200건을 다 두드려 429 를 200번 받지 않는다.
        throttled = False
        throttle_delay: float | None = None
        for run in batch:
            if run.run_id in held or run.run_id in moved:
                yield run, Transient(f"{run.run_id}: 보류 · 검수 대기 · 패스 — 보내지 않음")
                continue
            if throttled:
                yield run, Overloaded(throttle_delay)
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
                if stage is PROPOSALS:
                    parameters = {
                        **parameters,
                        "documents": _deliver_candidates(
                            store, output_uri, parameters["documents"]
                        ),
                    }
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
                # extractor(0.0.2~)는 input_uri로 폴더를 받는다. 앞 단계(수집) run의 출력
                # 폴더를 넘기고, 읽을 원본 파일은 documents로 준다.
                if stage.component == "extractor" and not input_uri.endswith("/"):
                    input_uri = input_uri.rsplit("/", 1)[0] + "/"
                if stage.module_nm == "semantic_analysis":
                    input_uri = output_uri
                request = ExecuteRequest(
                    #: 그 밖의 단계는 원래 입력 주소를 그대로 넘긴다 (ADR 0014).
                    input_uri=input_uri,
                    #: 산출물 위치를 우리가 정한다. 저장하지 않는다. `run_id` 로
                    #: 계산되므로 재시도해도 같은 자리이고, 두 번 써도 안전하다.
                    output_uri=output_uri,
                    #: 신원은 이 주소가 짐 — 경로의 `run_id` 와 쿼리의 토큰.
                    #: 토큰은 저장돼 있지 않다. 여기서도 검증에서도 «계산»한다.
                    #: `a=` 는 시도 번호다. 토큰이 그 시도에 묶이므로 시도 1 의 늦은
                    #: 콜백은 시도 2 를 옮기지 못한다 (identity.py · `settle`).
                    callback_url=(
                        f"{settings.handler_callback_url.rstrip('/')}"
                        f"/callback/{run.run_id}?a={run.attempt_seq}&t={token}"
                    ),
                    parameters=parameters,
                )
                client.execute(request, run=run.module_nm or stage.module_nm)
            except Overloaded as exc:
                throttled = True
                throttle_delay = exc.retry_after or settings.retry_backoff_base_seconds or None
                exc.delay_seconds = throttle_delay
                yield run, exc
                continue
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
    #: 다른 단계 전용 키(`Stage.own_parameters`)만 제외.
    foreign = OWNED_PARAMETERS - set(stage.own_parameters if stage is not None else ())
    parameters = {key: value for key, value in job.parameters.items() if key not in foreign}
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
    """사슬에서 이 run 바로 앞 단계. 첫 단계나 판 스냅샷에는 «앞»이 없다.

    제안 가져오기는 사슬 밖이지만 읽는 문서가 있다 — 검토받는 단계의 앞 단계(의미 분석)다.
    """
    if (run.component_nm, run.module_nm) == (PROPOSALS.component_nm, PROPOSALS.module_nm):
        return PIPELINE[PIPELINE.index(reviewed_stage()) - 1]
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


def _deliver_candidates(
    store: ObjectStore, output_uri: str, documents: Sequence[dict[str, str]]
) -> list[dict[str, str]]:
    """제안 가져오기를 보내기 «전»에 문서마다 `candidates.json` 을 그 run 폴더로 놓는다.

    governance 는 자기 run 폴더만 읽는다 — 다른 컴포넌트의 경로를 뒤지지 않는다. 그래서 의미
    분석 산출물 옆의 묶음을 `{run 폴더}/candidates/{document_id}.json` 으로 서버 쪽 복사하고, 보낼
    `documents[].uri` 를 그 사본으로 바꾼다. 판(gov.json)을 놓는 것과 같은 일이다.

    - 묶음이 없는 문서는 뺀다 — 낼 제안이 없었던 것이다. 전부 없으면 빈 목록으로 보낸다
    - 복사가 실패하면 `Transient` — 선점만 풀고 다음 주기에 다시 놓는다. 같은 원본을 같은
      자리에 다시 복사해도 결과가 같다
    """
    delivered: list[dict[str, str]] = []
    for document in documents:
        source = _candidates_of(document["uri"])
        located = uri.parse(source)
        target = f"{output_uri}{CANDIDATES_DIR}{document['document_id']}.json"
        try:
            if not store.exists(located.bucket, located.key):
                continue
            store.copy(source, target)
        except Exception as exc:  # noqa: BLE001 — 스토리지 사정이다. 다음 주기에 다시 놓는다
            raise Transient(f"{source}: candidates.json 을 놓지 못했다 — {exc}") from exc
        delivered.append({"document_id": document["document_id"], "uri": target})
    return delivered


def _candidates_of(output_uri: str) -> str:
    """의미 분석 run 이 보고한 `output_uri` 옆의 `candidates.json`. 폴더면 그 밑, 파일이면 옆."""
    folder = output_uri if output_uri.endswith("/") else output_uri.rsplit("/", 1)[0] + "/"
    return folder + CANDIDATES_FILENAME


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
    #: 019 — 범위 재수행의 끝 칸을 마쳤으면 다음을 열지 않는다. 멈추는 자리는 여기 하나다.
    job = repo.job(run.job_id)
    stage = stage_of(run.component_nm, run.module_nm)
    to_stage = job.rerun_to_stage if job is not None else None
    if stage is PROPOSALS:
        #: 가져오기는 성공이든 실패든 끝나면 검토받는 단계의 배리어를 다시 본다 — 이번에는
        #: 결과가 있으므로 연다. 실패했으면 검수 대기로 연다 (`_review_gate`).
        reviewed = reviewed_stage()
        if not beyond(reviewed, to_stage):
            _open_barrier(repo, settings, run.job_id, reviewed, _module_of(repo, reviewed))
    elif completed:
        if stage is None or not ends_range(stage, to_stage):
            open_next(repo, settings, run)
    else:
        _open_barrier_after_failure(repo, settings, run, to_stage=to_stage)
    #: run 이 terminal 이 되는 경로 전부가 여기서 Job 을 닫는다 (`OR-101`).
    _settle(repo, run.job_id)


def _settle(repo: Transitions, job_id: int) -> None:
    """Job 을 닫거나(열린 run 0 → DONE) 검수 대기로 세운다. **`settle_job` 을 부르는 유일한 자리.**

    run 이 terminal 이 되는 경로(`close_run`)와, run 을 직접 옮기는 019 의 경로(범위 재수행 ·
    실행 중 hold 켜기 · 검수 반려)가 전부 여기를 지난다. 흩뿌리면 다음 경로가 생겼을 때
    아무도 모른다 (`test_job_closes_on_every_path`).
    """
    repo.settle_job(job_id)


def _open_barrier_after_failure(
    repo: Transitions, settings: OrchestratorSettings, run: Run, *, to_stage: str | None = None
) -> str | None:
    """실패 확정된 run 뒤의 첫 배리어 판정을 시도한다. 배리어가 없으면 아무것도 안 한다.

    범위 재수행의 끝 칸(`to_stage`)을 넘는 배리어는 열지 않는다 (019).
    """
    stage = next_stage(run.component_nm, run.module_nm)
    while stage is not None and stage.run_type != RunType.N_FILE:
        stage = next_stage(stage.component_nm, stage.module_nm)
    if stage is None or beyond(stage, to_stage):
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
        settings=settings,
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

    hold = False
    if stage.needs_review:
        verdict = _review_gate(repo, settings, job_id, parents)
        if verdict is None:
            return None  # 가져오기가 아직이다. 그것이 끝나면 `close_run` 이 다시 부른다
        hold = verdict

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
        settings=settings,
        hold=hold,
    )


def _review_gate(
    repo: Transitions, settings: OrchestratorSettings, job_id: int, parents: Sequence[Run]
) -> bool | None:
    """검토받는 단계를 열어도 되나 — `None` 이면 아직, 아니면 검수 대기(`STANDBY`)로 열지 여부.

    - 가져오기 run 이 없으면 연다. 입력은 앞 단계 컴포넌트의 프리픽스, 부모는 앞 단계의 성공
      run 들이다 — 읽을 문서가 간선으로 정해진다 (`_documents`)
    - 앞 단계가 마지막 가져오기보다 «나중에» 끝났으면 그 가져오기는 지난 제안이다. 새 시도를
      연다 — 범위 재수행이 의미 분석을 다시 돌린 경우다. 관계 분석부터 다시 돌리면 앞 단계가
      그대로라 다시 가져오지 않는다. 재수행 시작 시각과 비교하지 않는 이유 — 같은 요청 안에서
      연 가져오기도 그 시각보다 앞서 찍혀 끝날 때마다 다시 열린다
    - 아직 열려 있으면 기다린다
    - 성공이면 새로 만든 후보(`status_msg` 의 `created`)가 있을 때만 검수 대기다
    - 실패 · 중단이면 검수 대기다 — 무엇이 들어갔는지 사람이 봐야 한다
    """
    module = _module_of(repo, PROPOSALS)
    latest = next(iter(repo.stage_runs(job_id, module.module_id)), None)
    if latest is None:
        _open(
            repo,
            module,
            PROPOSALS,
            job_id=job_id,
            input_uri=_barrier_input(settings, job_id, PROPOSALS, parents),
            parents=parents,
        )
        return None
    if _superseded(latest, parents):
        child = repo.reopen_for_rerun(
            latest, status=RunStatus.REQUESTED, retry_budget=settings.max_attempt_count
        )
        if child is not None:
            repo.link_inputs(child, parents)
            return None
    if latest.status in RUN_OPEN:
        return None
    if latest.status is not RunStatus.COMPLETED:
        return True
    return _created(latest) != 0


def _superseded(latest: Run, parents: Sequence[Run]) -> bool:
    """끝난 가져오기보다 나중에 끝난 앞 단계 run 이 있나 — 제안이 새로 나왔나."""
    if latest.status not in RUN_TERMINAL or latest.created_at is None:
        return False
    return any(p.completed_at is not None and p.completed_at > latest.created_at for p in parents)


def _created(run: Run) -> int | None:
    """가져오기가 새로 만든 후보 수 (`status_msg` 의 `created`). 읽을 수 없으면 `None`.

    `None` 은 0 이 아니다 — 모르면 검수 대기로 연다 (interface.md `GV-IF-002`).
    """
    try:
        created = json.loads(run.status_msg or "")["created"]
    except (ValueError, TypeError, KeyError):
        return None
    return created if isinstance(created, int) else None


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
    settings: OrchestratorSettings | None = None,
    hold: bool = False,
) -> str | None:
    """run 1개를 «계산해서» 생성하고 부모 간선을 쓴다. 이미 있으면 `None`.

    `job_connection_id` 는 목적지로 보내는 단계만 채운다. `run_id` 재료이기도 해서,
    같은 프리픽스라도 목적지가 다르면 다른 run 이 된다. `doc_id` 는 1-file 단계만
    채운다 — 앞 run 의 값이다 (017).

    **열린 자식의 간선은 행이 있든 없든 쓴다.** 배리어의 형제 콜백이 같은 자식을 두 번 «열면»
    두 번째는 행이 없지만(`ON CONFLICT`), 그 사이 성공으로 바뀐 부모가 있을 수 있다.
    간선도 `ON CONFLICT` 라 두 번 써도 한 벌이다. 끝난 자식의 계보는 당시 입력을 유지한다.

    019 — 도착한 칸의 standby 와 범위 재수행을 여기서 가른다 (설계 0008 §3.4 · §3.5).

    - pass 칸 standby → 컴포넌트를 부르지 않고 기존 결과를 채택한 시도를 넣고 곧바로 잇는다
    - hold 칸 standby → `STANDBY`(검수 대기)로 연다. `hold` 를 주면(제안 가져오기가 새 후보를
      만들었다) standby 가 안 걸린 칸도 그렇게 연다
    - 범위 재수행 중이고 자식의 최신 시도가 재수행보다 먼저 만들어졌으면 «지난 결과» —
      같은 run_id 에 새 시도를 연다(덮어쓰기). 판 스냅샷은 다시 받지 않는다 (결정 4)

    023 — 칸에 검토(`review_stages`)가 걸렸으면 종류와 무관하게 `STANDBY` 로 연다. 멈추는
    자리는 칸의 첫 단계 하나 — `package` 는 봉인 앞에서만 멈추고 발행은 이어서 돈다. pass 가
    같이 걸렸으면 pass 우선. 건너뛴 칸에는 검토할 새 결과가 없기 때문.
    """
    job = repo.job(job_id)
    rid = identity.run_id(job_id, module.module_id, job_connection_id, input_uri)
    existing = repo.run(rid)
    kind = stage.standby if job is not None and stage.stage_id in job.standby_stages else ""
    if kind == STANDBY_PASS and settings is not None:
        return _pass(
            repo,
            settings,
            module,
            stage,
            job=job,
            rid=rid,
            existing=existing,
            input_uri=input_uri,
            job_connection_id=job_connection_id,
            parents=parents,
            doc_id=doc_id,
        )
    held = kind == STANDBY_HOLD or hold or _under_review(job, stage)
    status = RunStatus.STANDBY if held else RunStatus.REQUESTED

    if existing is not None and settings is not None and _stale(existing, job, stage):
        child = repo.reopen_for_rerun(
            existing, status=status, retry_budget=settings.max_attempt_count
        )
        if child is not None:
            if parents:
                repo.link_inputs(child, parents)
            return rid

    created = repo.open_run(
        run_id=rid,
        job_id=job_id,
        module_id=module.module_id,
        run_type=stage.run_type,
        input_uri=input_uri,
        job_connection_id=job_connection_id,
        doc_id=doc_id,
        status=status,
    )
    if parents:
        child = repo.run(rid)
        if child is None:  # pragma: no cover — 방금 INSERT 했거나 이미 있던 행이다
            raise RuntimeError(f"{rid}: 열었는데 읽히지 않는다")
        if child.status not in RUN_TERMINAL:
            repo.link_inputs(child, parents)
    return rid if created else None


def _under_review(job: Job | None, stage: Stage) -> bool:
    """이 단계가 검토가 걸린 칸의 첫 단계인가 (ddl/023)."""
    if job is None or stage.stage_id not in job.review_stages:
        return False
    return stages_of(stage.stage_id)[0] is stage


def _stale(existing: Run, job: Job | None, stage: Stage) -> bool:
    """범위 재수행 중이고 이 run 의 최신 시도가 «지난 결과» 인가 — 다시 열 자리인가.

    칸이 없는 단계(판 스냅샷)는 다시 열지 않는다 — Job 의 첫 판을 계속 쓴다 (결정 4).
    """
    if job is None or job.rerun_started_at is None or not stage.stage_id:
        return False
    if existing.status not in RUN_TERMINAL or existing.created_at is None:
        return False
    return existing.created_at < job.rerun_started_at


def _pass(
    repo: Transitions,
    settings: OrchestratorSettings,
    module: ModuleRef,
    stage: Stage,
    *,
    job: Job | None,
    rid: str,
    existing: Run | None,
    input_uri: str,
    job_connection_id: int | None,
    parents: Sequence[Run],
    doc_id: str | None,
) -> str | None:
    """pass 칸에 도착 — 그 문서의 기존 성공 결과를 채택한 시도를 넣고 곧바로 다음을 잇는다.

    - 이미 처리 중이거나(열린 시도) 이번 재수행에서 이미 넣은 자리면 아무것도 안 한다
    - 채택할 결과는 그 문서(`doc_id`)의 그 단계 최신 성공 시도다
    - 결과가 없으면(요청 검사 뒤에 사라짐) 그 문서만 `FAILED` 로 닫는다
    - **컴포넌트를 부르지 않는다.** 센서도 거치지 않고 이 트랜잭션 안에서 `close_run` 까지 간다
    """
    if existing is not None and existing.status not in RUN_TERMINAL:
        return None
    if (
        existing is not None
        and job is not None
        and job.rerun_started_at is not None
        and not _stale(existing, job, stage)
    ):
        return None
    adopt = repo.latest_success_by_doc(job.job_id if job else 0, module.module_id).get(doc_id or "")
    closed = repo.insert_closed(
        run_id=rid,
        job_id=job.job_id if job else 0,
        module_id=module.module_id,
        run_type=stage.run_type,
        input_uri=input_uri,
        status=RunStatus.COMPLETED if adopt is not None else RunStatus.FAILED,
        status_msg=(
            passed_msg(adopt)
            if adopt is not None
            else "패스할 결과 없음 — 이 문서의 기존 성공 결과가 없다"
        ),
        previous=existing,
        output_uri=adopt.output_uri if adopt is not None else None,
        job_connection_id=job_connection_id,
        doc_id=doc_id,
    )
    if closed is None:
        return None
    if parents:
        repo.link_inputs(closed, parents)
    close_run(repo, settings, closed, completed=adopt is not None)
    return rid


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
    - `ABORTED` 는 건너뛴다 — 사람이 접은 run 은 빼고 간다. 되살리는 것은 그 run 을
      짚어서 하는 재시도(`retry_run`)와 범위 재수행이다
    - `DRAFT` · `CANCELED` Job 은 `ValueError` — 시작은 `POST /jobs/{id}/start`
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
        #: 모듈마다 한계가 다르다 (설계 0008 R4). 카탈로그에 없는 모듈은 전역 값이다.
        per_module = {
            module.module_id: settings.timeout_for(stage.component, stage.module_nm)
            for stage in (*PIPELINE, *SIDE_STAGES)
            if (module := repo.module(stage.component_nm, stage.module_nm)) is not None
        }
        for run in repo.expired(
            timeout_minutes=settings.execute_timeout_minutes,
            limit=settings.chunk_size,
            per_module=per_module,
        ):
            minutes = per_module.get(run.module_id, settings.execute_timeout_minutes)
            reason = f"{minutes}분 동안 콜백 없음"
            confirmed = repo.fail(
                run.run_id,
                status_msg=reason,
                max_attempt=settings.max_attempt_count,
                attempt_seq=run.attempt_seq,
                backoff_base_seconds=settings.retry_backoff_base_seconds,
                backoff_max_seconds=settings.retry_backoff_max_seconds,
            )
            if confirmed:
                close_run(repo, settings, run, completed=False)
            repo.commit()
            swept += 1
    return swept


# ── ⑤ 범위 재수행 · standby · 검수 (ddl/019, docs/design/0008 §3) ─────────


class Refused(Exception):
    """요청을 거절한다 — **아무것도 바꾸지 않았다.** API 가 `status` 로 답한다.

    `extra` 는 응답 본문에 함께 싣는 근거다 (어느 칸 · 결과 없는 문서 등).
    """

    def __init__(self, status: int, detail: str, **extra: object) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.extra = extra


@dataclass(frozen=True, slots=True)
class RerunStarted:
    """`rerun_range` 가 한 일. 보내는 것은 센서다 — 이 값은 «열었다» 까지다."""

    from_stage: str
    to_stage: str
    #: from 칸에서 새 시도를 열었거나(덮어쓰기) 새로 열었거나 패스한 run 수.
    reopened: int
    #: 앞 단계 결과가 없어 이번에 돌지 않는 run 수 — 1-file 에서 일부 문서만 성공한 경우.
    skipped: int
    started_at: object


def rerun_range(
    repo: Transitions,
    settings: OrchestratorSettings,
    job_id: int,
    *,
    from_stage: str,
    to_stage: str,
    requested_by: str | None = None,
) -> RerunStarted:
    """수행된 Job 의 `from_stage` ~ `to_stage` 칸을 이어서 다시 수행한다. **커밋하지 않는다.**

    - 같은 run_id 에 새 시도(`attempt_seq + 1`)를 연다 — 산출물 자리가 같아 덮어써진다
    - 입력은 이 Job 안의 «from 바로 앞 단계» 최신 성공 결과다. from 이 수집이면 등록 대상이다
    - `to_stage` 를 마치면 다음을 열지 않는다(`close_run`). 판 스냅샷은 다시 받지 않는다
    - 검수 대기 Job 은 대기 칸 앞까지만 허용 (`_refuse_range_over_review`)
    - 실행 중 Job 은 완료된 한 칸만 다시 연다. 원래 진행 범위를 유지한다
    - 거절(`Refused`)이면 아무것도 바꾸지 않는다 — 검사를 전부 마친 뒤에 쓴다
    """
    try:
        fi, ti = screen_index(from_stage), screen_index(to_stage)
    except ValueError as exc:
        raise Refused(422, str(exc)) from None
    if fi > ti:
        raise Refused(422, f"from({from_stage}) 이 to({to_stage}) 보다 뒤다")
    job = repo.job(job_id)
    if job is None:
        raise Refused(404, "모르는 job")
    if job.status is JobStatus.DRAFT:
        raise Refused(409, "수행된 적 없는 Job 이다 — 처음 실행은 POST /jobs/{job_id}/start")
    if job.status is JobStatus.RUNNING:
        if from_stage != to_stage:
            raise Refused(409, "실행 중에는 완료된 한 단계만 재실행할 수 있다")
        return _rerun_completed_stage(repo, settings, job, from_stage, requested_by=requested_by)
    if job.status not in (JobStatus.DONE, JobStatus.FAILED, JobStatus.STANDBY):
        raise Refused(409, f"실행 중이다 — 지금 상태: {job.status.value}")
    if job.status is JobStatus.STANDBY:
        _refuse_range_over_review(repo, job, ti)

    first = stages_of(from_stage)[0]
    module = _module_of(repo, first)
    index = PIPELINE.index(first)
    targets: list[Run] = []
    parents: list[Run] = []
    if index == 0:
        targets = repo.stage_runs(job_id, module.module_id)
        if not targets:
            raise Refused(409, "수집 대상이 없다 — 등록된 run 이 0건")
        docs = {t.doc_id for t in targets if t.doc_id}
        skipped = 0
    else:
        previous = PIPELINE[index - 1]
        previous_module = _module_of(repo, previous)
        parents = repo.completed_runs_in_stage(job_id, previous_module.module_id)
        if not parents:
            raise Refused(
                409,
                f"이전 컴포넌트 결과 없음 — {previous.stage_id} 에 성공한 run 이 없다",
                needs=previous.stage_id,
            )
        skipped = len(repo.stage_runs(job_id, previous_module.module_id)) - len(parents)
        docs = {p.doc_id for p in parents if p.doc_id}

    #: 범위 안 pass 칸 — 그 칸에 도착할 문서마다 채택할 결과가 있어야 한다 (결정 2026-10-26).
    for stage_id in SCREEN_STAGE_ORDER[fi : ti + 1]:
        if stage_id in job.standby_stages and standby_kind(stage_id) == STANDBY_PASS:
            missing = _missing_for_pass(repo, job_id, stage_id, docs)
            if missing:
                raise Refused(
                    409,
                    f"패스할 결과 없음 — {stage_id} 에 기존 결과가 없는 문서 {len(missing)}건",
                    stage=stage_id,
                    missing=sorted(missing)[:50],
                )
    if ti >= screen_index(PIPELINE[-1].stage_id) and repo.destination_of(job_id) is None:
        raise Refused(409, "목적지 connection 이 없다 — 발행할 수 없다")

    started_at = repo.start_rerun(job_id, to_stage=to_stage)
    if started_at is None:  # pragma: no cover — 위에서 상태를 봤다. 그 사이 바뀐 경우뿐이다
        raise Refused(409, "Job 상태가 바뀌었다 — 다시 요청한다")
    job = repo.job(job_id)
    reopened = 0
    if index == 0:
        for run in targets:
            reopened += int(
                _reopen_target(repo, settings, module, first, job, run, requested_by) is not None
            )
    else:
        for parent in parents:
            reopened += int(open_next(repo, settings, parent) is not None)
    #: 범위 전부가 패스로 끝났으면 열린 run 이 없다 — 여기서 닫는다.
    _settle(repo, job_id)
    return RerunStarted(
        from_stage=from_stage,
        to_stage=to_stage,
        reopened=reopened,
        skipped=max(0, skipped),
        started_at=started_at,
    )


def _rerun_completed_stage(
    repo: Transitions,
    settings: OrchestratorSettings,
    job: Job,
    stage_id: str,
    *,
    requested_by: str | None,
) -> RerunStarted:
    """진행 중인 Job의 완료 단계만 다시 연다. 기존 진행 범위와 후속 결과는 유지한다."""
    repo.lock_job_runs(job.job_id)
    current = repo.job(job.job_id)
    if current is None or current.status is not JobStatus.RUNNING:
        raise Refused(409, "Job 상태가 바뀌었다 — 다시 요청한다")
    job = current
    stages = stages_of(stage_id)
    targets = []
    for stage in stages:
        runs = repo.stage_runs(job.job_id, _module_of(repo, stage).module_id)
        if not runs or any(r.status is not RunStatus.COMPLETED or not r.output_uri for r in runs):
            raise Refused(409, "실행 중에는 모든 항목이 완료된 단계만 재실행할 수 있다")
        targets.extend(runs)
    if stage_id in job.standby_stages and standby_kind(stage_id) == STANDBY_PASS:
        raise Refused(409, "완료 단계의 패스 설정을 해제한 뒤 재실행한다")

    first = PIPELINE.index(stages[0])
    upstream = [_module_of(repo, s).module_id for s in PIPELINE[:first]]
    if first >= PIPELINE.index(reviewed_stage()):
        upstream.append(_module_of(repo, PROPOSALS).module_id)
    if repo.open_in_modules(job.job_id, upstream):
        raise Refused(409, "앞 단계의 대기·처리가 끝난 뒤 재실행한다")
    consumers = [*PIPELINE[first + len(stages) :]]
    if first <= PIPELINE.index(reviewed_stage()) - 1:
        consumers.append(PROPOSALS)
    for stage in consumers:
        for run in repo.stage_runs(job.job_id, _module_of(repo, stage).module_id):
            if run.status is RunStatus.RUNNING or (
                run.status is RunStatus.REQUESTED and run.requested_at is not None
            ):
                raise Refused(409, f"후속 단계 {stage.module_nm}의 전송·처리가 끝난 뒤 재실행한다")

    started = datetime.now(UTC)
    hold = stage_id in job.standby_stages and standby_kind(stage_id) == STANDBY_HOLD
    for run in targets:
        child = repo.reopen_for_rerun(
            run,
            status=RunStatus.STANDBY if hold else RunStatus.REQUESTED,
            retry_budget=settings.max_attempt_count,
            reopened_by=requested_by or "api",
        )
        if child is None:
            raise Refused(409, "그 사이에 다른 시도가 열렸다 — 다시 조회한다")
        repo.copy_input_edges(run.run_id, run.attempt_seq, child.attempt_seq)
    # rerun_to_stage/started_at은 원래 파이프라인의 범위다. 한 단계 재실행으로 덮지 않는다.
    _settle(repo, job.job_id)
    return RerunStarted(stage_id, stage_id, len(targets), 0, started)


def _refuse_range_over_review(repo: Transitions, job: Job, to_index: int) -> None:
    """검수 대기 Job 의 재수행 범위 검사.

    대기 중인 run 에는 새 시도를 열 수 없어 범위는 대기 칸 앞까지만 허용. 대기 칸에 닿는
    범위 재수행이 이미 있으면 거절. `rerun_to_stage` 를 덮어쓰면 그 범위의 끝 칸이 사라져
    승인 뒤 범위 밖 칸까지 진행되기 때문.
    """
    waiting = next(
        (
            index
            for index, stage_id in enumerate(SCREEN_STAGE_ORDER)
            if repo.runs_in_status(
                job.job_id,
                [_module_of(repo, stage).module_id for stage in stages_of(stage_id)],
                RunStatus.STANDBY,
            )
        ),
        None,
    )
    if waiting is None:  # pragma: no cover — Job 이 STANDBY 면 대기 run 이 있다
        return
    stage_id = SCREEN_STAGE_ORDER[waiting]
    if to_index >= waiting:
        raise Refused(409, f"검수 대기 칸 앞까지만 다시 수행한다 — {stage_id} 이 검수 대기다")
    if job.rerun_to_stage and screen_index(job.rerun_to_stage) >= waiting:
        raise Refused(409, f"범위 재수행의 검수 대기다 — {stage_id} 승인 · 반려 후 요청한다")


def _reopen_target(
    repo: Transitions,
    settings: OrchestratorSettings,
    module: ModuleRef,
    stage: Stage,
    job: Job | None,
    run: Run,
    requested_by: str | None,
) -> str | None:
    """수집 run 하나를 다시 연다 — 부모가 없어 `open_next` 를 지나지 않는 1단계의 자리."""
    if job is not None and stage.stage_id in job.standby_stages and stage.standby == STANDBY_PASS:
        return _pass(
            repo,
            settings,
            module,
            stage,
            job=job,
            rid=run.run_id,
            existing=run,
            input_uri=run.input_uri,
            job_connection_id=run.job_connection_id,
            parents=(),
            doc_id=run.doc_id,
        )
    child = repo.reopen_for_rerun(
        run,
        status=RunStatus.REQUESTED,
        retry_budget=settings.max_attempt_count,
        reopened_by=requested_by,
    )
    return child.run_id if child is not None else None


def _missing_for_pass(repo: Transitions, job_id: int, stage_id: str, docs: set[str]) -> set[str]:
    """`docs` 중 그 pass 칸에 채택할 기존 성공 결과가 없는 문서."""
    module = _module_of(repo, stages_of(stage_id)[0])
    return docs - set(repo.latest_success_by_doc(job_id, module.module_id))


def _arriving_docs(repo: Transitions, job_id: int, stage_id: str) -> set[str]:
    """그 칸에 도착할 수 있는 문서 — 바로 앞 단계에서 성공한 문서. 첫 칸이면 등록된 문서 전부."""
    first = stages_of(stage_id)[0]
    index = PIPELINE.index(first)
    if index == 0:
        return {
            r.doc_id for r in repo.stage_runs(job_id, _module_of(repo, first).module_id) if r.doc_id
        }
    previous = _module_of(repo, PIPELINE[index - 1])
    return set(repo.latest_success_by_doc(job_id, previous.module_id))


def set_standby(
    repo: Transitions,
    settings: OrchestratorSettings,
    job_id: int,
    stage_id: str,
    *,
    on: bool,
) -> tuple[str, ...]:
    """칸의 standby 를 켜거나 끈다. 바뀐 뒤 standby 칸 목록. **커밋하지 않는다.**

    - pass 칸을 켤 때: 그 칸에 도착할 문서 중 기존 결과가 없는 것이 있으면 거절 (409)
    - 실행 중에 켜면: hold 칸은 대기열(`REQUESTED`)을 검수 대기(`STANDBY`)로, pass 칸은
      대기열의 시도를 채택(`COMPLETED`)으로 닫고 다음 단계로 잇는다. 보낸 것은 끝까지 돈다
    - 끄면: 이후 도착분부터 그냥 실행한다. 이미 검수 대기인 run 은 승인 · 반려로만 움직인다
    """
    try:
        kind = standby_kind(stage_id)
    except ValueError as exc:
        raise Refused(404, str(exc)) from None
    job = repo.job(job_id)
    if job is None:
        raise Refused(404, "모르는 job")
    modules = [_module_of(repo, stage) for stage in stages_of(stage_id)]
    if on and kind == STANDBY_PASS:
        if job.status is JobStatus.DRAFT:
            raise Refused(409, f"수행된 적 없는 Job 이다 — {stage_id} 에 채택할 결과가 없다")
        missing = _missing_for_pass(repo, job_id, stage_id, _arriving_docs(repo, job_id, stage_id))
        if missing:
            raise Refused(
                409,
                f"패스할 결과 없음 — {stage_id} 에 기존 결과가 없는 문서 {len(missing)}건",
                stage=stage_id,
                missing=sorted(missing)[:50],
            )
    stages = repo.set_standby_stage(job_id, stage_id, on=on)
    if not on:
        return stages
    module_ids = [m.module_id for m in modules]
    if kind == STANDBY_HOLD:
        repo.move_runs(job_id, module_ids, source=RunStatus.REQUESTED, target=RunStatus.STANDBY)
        _settle(repo, job_id)
        return stages
    adopt_by_doc = repo.latest_success_by_doc(job_id, modules[0].module_id)
    for run in repo.runs_in_status(job_id, module_ids, RunStatus.REQUESTED):
        adopt = adopt_by_doc.get(run.doc_id or "")
        if adopt is None:  # pragma: no cover — 위의 검사가 막는다
            continue
        closed = repo.pass_requested(run, adopt)
        if closed is not None:
            close_run(repo, settings, closed, completed=True)
    return stages


def set_review(repo: Transitions, job_id: int, stage_id: str, *, on: bool) -> tuple[str, ...]:
    """칸의 검토를 켜거나 끈다 (ddl/023). 바뀐 뒤 검토 칸 목록. 커밋하지 않는다.

    - 켜면 그 칸에 도착하는 run 이 `STANDBY` 로 열린다. 실행 중이면 칸의 첫 단계 대기열
      (`REQUESTED`)도 `STANDBY` 로 이동. 보낸 run 은 끝까지 수행
    - 끄면 이후 도착분부터 그냥 실행. 이미 검수 대기인 run 은 승인 · 반려로만 이동
    - 첫 칸(`ingest`)은 검토할 앞 칸 결과가 없어 거절
    """
    if not stages_of(stage_id):
        raise Refused(404, f"모르는 단계: {stage_id!r}")
    if stage_id not in REVIEW_STAGES:
        raise Refused(
            422, f"{stage_id} 에는 검토를 걸 수 없다 — {', '.join(REVIEW_STAGES)} 중 하나"
        )
    if repo.job(job_id) is None:
        raise Refused(404, "모르는 job")
    stages = repo.set_review_stage(job_id, stage_id, on=on)
    if on:
        first = _module_of(repo, stages_of(stage_id)[0])
        repo.move_runs(
            job_id, [first.module_id], source=RunStatus.REQUESTED, target=RunStatus.STANDBY
        )
        _settle(repo, job_id)
    return stages


def standby_count(repo: Transitions, job_id: int, stage_id: str) -> int:
    """그 칸에 남은 검수 대기(`STANDBY`) run 수."""
    modules = _stage_modules(repo, job_id, stage_id)
    return len(repo.runs_in_status(job_id, modules, RunStatus.STANDBY))


def approve_stage(
    repo: Transitions, job_id: int, stage_id: str, *, run_ids: Sequence[str] | None = None
) -> int:
    """검수 승인 — 그 칸의 `STANDBY` run 을 큐(`REQUESTED`)로. 승인한 수. **커밋하지 않는다.**

    범위 재수행의 끝 칸보다 뒤 칸을 승인하면 원래 진행의 재개이므로 끝 칸 표시 해제. 유지 시
    승인한 칸이 끝나도 다음 칸 미개방. 그 재수행이 아직 돌고 있으면 입력이 덮어써지는 중이라 거절.

    `run_ids` 지정 시 그 run 만 승인 (ddl/023). 그 칸의 검수 대기가 아닌 run 이 섞이면 거절.
    """
    modules = _stage_modules(repo, job_id, stage_id)
    job = repo.job(job_id)
    if job is None:  # pragma: no cover — `_stage_modules` 가 막는다
        raise Refused(404, "모르는 job")
    past_range = beyond(stages_of(stage_id)[0], job.rerun_to_stage)
    if past_range and job.status is JobStatus.RUNNING:
        raise Refused(409, f"앞 칸 재수행이 진행 중이다 — 끝난 뒤 {stage_id} 을 승인한다")
    picked = _picked(run_ids)
    moved = repo.move_runs(
        job_id, modules, source=RunStatus.STANDBY, target=RunStatus.REQUESTED, run_ids=picked
    )
    _check_moved(moved, picked, stage_id)
    if past_range:
        repo.clear_rerun_to_stage(job_id)
    repo.wake_job(job_id)
    return moved


def reject_stage(
    repo: Transitions,
    settings: OrchestratorSettings,
    job_id: int,
    stage_id: str,
    *,
    rejected_by: str | None = None,
    run_ids: Sequence[str] | None = None,
) -> int:
    """검수 반려 — 그 칸의 `STANDBY` run 을 `ABORTED` 로 접는다. 다음 단계는 열지 않는다.

    반려한 수. 열린 run 이 없어지면 Job 은 `DONE`. **커밋하지 않는다.**

    `run_ids` 지정 시 그 run 만 반려 (ddl/023). 문서마다 run 이 따로인 단계(`1-file`)에서는
    그 문서만 빼고 진행 — `cancel_run` 과 같은 뒤처리라, 마지막 열린 run 이었으면 뒤의 첫
    배리어가 나머지 문서로 열린다. Job 당 1건인 단계는 run 이 곧 칸이라 칸 반려와 동일.
    """
    modules = _stage_modules(repo, job_id, stage_id)
    reason = f"검수 반려 — {rejected_by or '사용자'}"
    picked = _picked(run_ids)
    if picked is not None and stages_of(stage_id)[0].run_type == RunType.ONE_FILE:
        waiting = {
            str(run.run_id): run for run in repo.runs_in_status(job_id, modules, RunStatus.STANDBY)
        }
        _check_moved(len(waiting.keys() & set(picked)), picked, stage_id)
        for run_id in picked:
            repo.abort_open_runs(job_id, reason=reason, run_id=run_id)
            close_run(repo, settings, waiting[run_id], completed=False)
        return len(picked)
    moved = repo.move_runs(
        job_id,
        modules,
        source=RunStatus.STANDBY,
        target=RunStatus.ABORTED,
        status_msg=reason,
        run_ids=picked,
    )
    _check_moved(moved, picked, stage_id)
    _settle(repo, job_id)
    return moved


def _picked(run_ids: Sequence[str] | None) -> list[str] | None:
    """요청이 고른 run — 중복 제거, 순서 유지. 미지정이면 `None`(칸 전체)."""
    return None if run_ids is None else list(dict.fromkeys(str(r) for r in run_ids))


def _check_moved(moved: int, picked: Sequence[str] | None, stage_id: str) -> None:
    """옮긴 수가 요청과 맞나 — 아니면 거절. 호출자가 롤백한다."""
    if moved == 0:
        raise Refused(409, f"{stage_id} 에 검수 대기(STANDBY) run 이 없다")
    if picked is not None and moved != len(picked):
        raise Refused(
            409,
            f"{stage_id} 의 검수 대기(STANDBY)가 아닌 run 이 섞였다 —"
            f" 요청 {len(picked)}건 중 {moved}건만 해당",
        )


def _stage_modules(repo: Transitions, job_id: int, stage_id: str) -> list[int]:
    if not stages_of(stage_id):
        raise Refused(404, f"모르는 단계: {stage_id!r}")
    if repo.job(job_id) is None:
        raise Refused(404, "모르는 job")
    return [_module_of(repo, stage).module_id for stage in stages_of(stage_id)]


def cancel_job(repo: Transitions, job_id: int, *, cancelled_by: str | None = None) -> int:
    """우리 쪽 취소 — Job 의 열린 run 을 전부 `ABORTED` 로 접는다. 접은 수. **커밋하지 않는다.**

    - 컴포넌트에는 아무것도 보내지 않는다 (설계 0008 §5A). 보낸 run 은 컴포넌트가 끝까지
      처리하고, 그 콜백은 200 already 로 받고 결과는 버린다
    - 다음 단계를 열지 않는다. 열린 run 이 없어지므로 Job 은 `DONE` 이 된다 — 다시 돌리려면
      범위 재수행(`rerun_range`)이나 run 재시도(`retry_run`)가 취소한 run 에 새 시도를 연다
    - 단계 하나만 접는 취소는 두지 않는다 — 앞 단계 콜백이 곧 다시 연다. 단계를 세우려면
      standby(hold)를 쓴다
    """
    job = repo.job(job_id)
    if job is None:
        raise Refused(404, "모르는 job")
    if job.status not in (JobStatus.RUNNING, JobStatus.STANDBY):
        raise Refused(409, f"진행 중이 아니다 — 지금 상태: {job.status.value}")
    aborted = repo.abort_open_runs(job_id, reason=f"사용자 취소 — {cancelled_by or '사용자'}")
    _settle(repo, job_id)
    return aborted


# ── run 한 건 — 정지 · 재시도 ────────────────────────────────────────
#
# 문서 하나가 run 하나인 단계(`1-file`)만이다. Job 당 1건인 단계(`n-file`)는 run 이 곧
# 단계라 단계 단위 조작(보류 · 검수 · 단계 재실행 · 범위 재수행)이 같은 일을 한다.


def _document_run(repo: Transitions, run_id: str) -> tuple[Run, Stage]:
    """run 한 건으로 다룰 수 있는 run 인가 — 아니면 거절한다."""
    #: 경로에서 온 값이다. UUID 가 아니면 DB 가 캐스팅에서 터진다 — 「없다」로 답한다.
    try:
        UUID(run_id)
    except ValueError:
        raise Refused(404, "모르는 run") from None
    run = repo.run(run_id)
    if run is None:
        raise Refused(404, "모르는 run")
    stage = stage_of(run.component_nm, run.module_nm)
    if stage is None or stage.run_type != RunType.ONE_FILE:
        raise Refused(
            409,
            f"{run.module_nm} 은 Job 당 1건인 단계다 — 단계 단위로 다룬다"
            " (보류 · Job 취소 · 단계 재실행 · 범위 재수행)",
            run_type=run.run_type,
        )
    return run, stage


def cancel_run(
    repo: Transitions,
    settings: OrchestratorSettings,
    run_id: str,
    *,
    cancelled_by: str | None = None,
) -> Run:
    """run 한 건을 `ABORTED` 로 접는다. 접기 «전»의 run 을 돌려준다. **커밋하지 않는다.**

    - `cancel_job` 과 같은 규칙이다 — 컴포넌트에는 아무것도 보내지 않는다. 보낸 run 은
      컴포넌트가 끝까지 처리하고, 그 콜백은 200 already 로 받고 결과는 버린다
    - 그 문서는 빼고 간다. 실패 확정과 같은 뒤처리(`close_run`)라, 이 run 이 단계의 마지막
      열린 run 이었으면 뒤의 첫 배리어가 나머지 문서로 열린다
    - 열린 run 이 없어지면 Job 은 닫힌다
    """
    run, _ = _document_run(repo, run_id)
    job = repo.job(run.job_id)
    if job is None or job.status not in (JobStatus.RUNNING, JobStatus.STANDBY):
        state = job.status.value if job is not None else "없음"
        raise Refused(409, f"Job 이 진행 중이 아니다 — 지금 상태: {state}")
    if run.status not in (RunStatus.REQUESTED, RunStatus.STANDBY, RunStatus.RUNNING):
        raise Refused(409, f"열린 run 이 아니다 — 지금 상태: {run.status.value}")
    folded = repo.abort_open_runs(
        run.job_id, reason=f"사용자 취소 — {cancelled_by or '사용자'}", run_id=run.run_id
    )
    if not folded:
        raise Refused(409, "그 사이에 run 이 끝났다 — 다시 조회한다")
    close_run(repo, settings, run, completed=False)
    return run


def retry_run(
    repo: Transitions,
    settings: OrchestratorSettings,
    run_id: str,
    *,
    reopened_by: str | None = None,
) -> bool:
    """`FAILED` · `ABORTED` run 한 건에 새 시도를 연다. 보류에 걸렸으면 `True`. **커밋하지 않는다.**

    - 같은 run_id 에 `attempt_seq + 1` 이다. 산출물 자리가 같고 재시도 횟수는 새로 센다
    - 보낸 뒤 접은 run 은 컴포넌트가 아직 처리 중일 수 있다. 그동안은 거절한다 — 옛 시도와
      새 시도가 같은 자리에 함께 쓴다. 콜백이 오거나 실행 타임아웃이 지나면 열린다
    - 닫힌 Job(`DONE` · `FAILED`)과 검수 대기 Job 은 다시 `RUNNING` 이 된다
    - 이미 열린 뒤 단계(관계 분석 · 패키징)는 다시 돌지 않는다. 이 문서를 거기까지 넣으려면
      범위 재수행을 쓴다
    """
    run, stage = _document_run(repo, run_id)
    job = repo.job(run.job_id)
    if job is None or job.status in (JobStatus.DRAFT, JobStatus.CANCELED):
        state = job.status.value if job is not None else "없음"
        raise Refused(409, f"다시 열 수 없는 Job 이다 — 지금 상태: {state}")
    if run.status not in (RunStatus.FAILED, RunStatus.ABORTED):
        raise Refused(409, f"FAILED · ABORTED run 만 다시 연다 — 지금 상태: {run.status.value}")
    timeout = settings.timeout_for(stage.component, stage.module_nm)
    if repo.abort_in_flight(run, zombie_minutes=timeout):
        raise Refused(
            409,
            "컴포넌트가 접은 시도를 아직 처리 중일 수 있다 — 그 콜백이 오거나"
            f" 실행 타임아웃({timeout}분)이 지난 뒤 다시 연다",
        )
    reopened = repo.retry_failed(
        run,
        retry_budget=settings.max_attempt_count,
        backfill_engine_run_id=None,
        reopened_by=reopened_by or "api",
        include_aborted=True,
    )
    if not reopened:
        raise Refused(409, "그 사이에 다른 시도가 열렸다 — 다시 조회한다")
    #: 열어 둔 것이 있으면 Job 도 열어야 `settle_job` 이 나중에 닫을 수 있다.
    repo.resume_job(run.job_id)
    repo.wake_job(run.job_id)
    return any(h.module_id is None or h.module_id == run.module_id for h in repo.holds(run.job_id))


#: 화면 칸 순서 — 범위 검사가 칸 이름으로 자른다.
SCREEN_STAGE_ORDER: tuple[str, ...] = tuple(dict.fromkeys(s.stage_id for s in PIPELINE))


# ── 도우미 ──────────────────────────────────────────────────────────


def _in_flight(repo: Transitions, stage: Stage, zombie_minutes: int | None = None) -> int:
    """그 단계의 한도 키(`Stage.component`)를 공유하는 모듈 «전부»의 처리 중 수 (설계 0008 R1).

    한도는 컴포넌트 키(`dce` · `packager`)로 읽는다 — 그 키는 곧 `.env` 의 주소 한 줄, 컨테이너
    하나다. 모듈 하나씩 세면 의미 분석 · 관계 분석(봉인 · 발행)이 각자 한도만큼 보내 그
    컨테이너에 한도의 두 배가 몰린다. 세는 단위를 한도를 읽는 키와 맞춘다.
    """
    module_ids = [
        module.module_id
        for other in (*PIPELINE, *SIDE_STAGES)
        if other.component == stage.component
        and (module := repo.module(other.component_nm, other.module_nm)) is not None
    ]
    if zombie_minutes is None:
        return repo.open_count_in(module_ids)
    #: 021 — 취소했지만 컴포넌트가 아직 처리 중일 수 있는 run 도 센다 (실행 타임아웃 안).
    return repo.open_count_in(module_ids, zombie_minutes=zombie_minutes)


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
            in_flight=_in_flight(
                repo, stage, settings.timeout_for(stage.component, stage.module_nm)
            ),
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
