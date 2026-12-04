"""단계 본문. run 생성 · 전송 · 만료 회수 · 재수행 · 검수.

엔진(dagster)을 모르는 일반 함수. 배선(`definitions.py`)과 API(`api.py`)가 호출.

    start_jobs()       RUNNING Job 의 REGISTERED run 을 REQUESTED(대기열)로 이동
    run_submit(단계)   health 확인 후 컨테이너로 전송. 닿지 않으면 오래 못 보낸 run 을 접음
    close_run(run)     run 이 terminal 이 된 뒤처리. 다음 단계를 열고 Job 을 닫음
    run_sweep()        만료된 run 회수
    reopen_stage(단계) 끊긴 단계를 다시 엶. 재실행 API 와 엔진 백필이 공용 (설계 0003 §2.5)
    rerun_range(범위)  수행된 Job 의 from~to 칸을 같은 run_id 새 시도로 재수행 (설계 0008 §3)
    set_standby(칸)    칸 standby. pass 는 기존 결과 채택, hold 는 검수 대기(STANDBY)
    approve · reject   검수. STANDBY 를 대기열로 보내거나(승인) 접음(반려)

- 폴링 없음. `RUNNING → COMPLETED` 는 콜백(`api.py`, :3071) 담당
- 전송 전 health 확인은 배치당 1회 (interface.md §2.1)
- 다음 run 을 여는 곳이 계보를 기록하는 곳 (`_open` → `link_inputs`). run 사이 관계는
  추정이 아니라 같은 트랜잭션의 간선 행 (ddl/007)

DB 연결 · 커서가 스레드 안전하지 않으므로 스레드풀에서 호출 불가.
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

#: 판 스냅샷이 의미 분석 run 폴더에 복사될 때의 파일 이름 (interface.md `DC-IF-001`).
POLICY_FILENAME = "gov.json"
#: 의미 분석이 문서마다 산출물 옆에 남기는 제안 묶음 (interface.md `GV-IF-002`).
CANDIDATES_FILENAME = "candidates.json"
#: 제안 가져오기 run 폴더 안의 묶음 위치. `{run 폴더}/candidates/{document_id}.json`.
CANDIDATES_DIR = "candidates/"

# ── ① Job 시작 ──────────────────────────────────────────────────────


def start_jobs() -> int:
    """시작되지 않은 Job 을 대기열에 올림. 옮긴 run 수 반환.

    - 대상은 `RUNNING` 인데 `REGISTERED` run 이 남은 Job. 1단계 run 은 Job 생성 시 이미
      `REGISTERED` 로 등록되어 있어 상태만 `REQUESTED` 로 이동. 같은 트랜잭션에서 판
      스냅샷 run 생성
    - run 이 0건인 `RUNNING` Job 은 사유를 남기고 닫음 (`OR-103`). 남겨 두면 영구 대상이 되어
      센서가 30초마다 빈 런을 띄우기 때문
    """
    settings = OrchestratorSettings()
    moved = 0
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        for job_id in repo.jobs_to_activate(limit=settings.chunk_size):
            moved += repo.activate(job_id)
            # Job 의 판을 이 시점에 고정 (ddl/015). 의미 분석은 이 run 이 끝나야 전송.
            _open_policy(repo, settings, job_id)
            repo.commit()
        for job_id in repo.jobs_without_runs(limit=settings.chunk_size):
            # 대상 없이 시작된 Job. 열어 둘 이유가 없어 닫음. 사유는 `job.status_msg` 에 기록.
            repo.abort_job(job_id, "대상 파일이 없음 — 등록된 run 이 0건")
            repo.commit()
    return moved


# ── ② 보내기 ────────────────────────────────────────────────────────


def run_submit(component_nm: str, module_nm: str, *, run_ref: str) -> StageResult:
    """단계 대기열을 선점해 컨테이너로 전송.

    설정 읽기와 DB 연결은 여기서 수행. 배선(`definitions.py`)은 호출만 담당.

    Args:
        component_nm: 단계의 컴포넌트 이름.
        module_nm: 단계의 모듈 이름. `component_nm` 과 짝으로 단계를 식별.
        run_ref: 이 호출을 돌리는 엔진 실행 ID (`context.run_id`). 선점한 행의
            `dispatch_engine_run_id` 로 기록. 우리 run 과 엔진 run 의 유일한 연결 (ddl/010).

    Raises:
        ValueError: 표에 없는 단계, 카탈로그에 없는 모듈, 또는 주소 미설정.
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

        # 전송 전 health 확인 (interface.md §2.1). 배치당 1회. 실패하면 선점 없이 반환.
        # 선점 후 되돌리는 것보다 비용이 작기 때문.
        try:
            report = client.health()
        except ComponentUnreachable as exc:
            abandoned = abandon_unsent(repo, settings, module, cause=str(exc))
            return StageResult(
                stage=f"{stage.component_nm}/{stage.module_nm}",
                failed=abandoned,
                note=f"{exc} — 집지 않고 다음 주기",
            )

        # health 의 `runs` 는 선택 필드. 이 필드를 보내는 컴포넌트만 이 검사 대상.
        if report.opens(stage.module_nm) is False:
            # 보내도 전부 404 라 선점하지 않음. 예외로 끝내면 run 에 기록이 남지 않아 재시도
            # 한도와 시간 한도가 모두 적용되지 않고 30초마다 무한 반복되기 때문(주소가 stub 을
            # 가리키는 설정 오류 사례). 닿지 않을 때와 같이 `dispatch_timeout_minutes` 경과 후 접음.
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

        # 컴포넌트가 처리 중인 만큼 덜 보냄. 처리 중 수는 같은 한도 키의 열린 run 수 (`_in_flight`).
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
            # 전송 중 확정된 실패도 콜백 실패와 같은 뒤처리 경로.
            on_closed=lambda run: close_run(repo, settings, run, completed=False),
            dispatch_engine_run_id=run_ref,
            backoff_base_seconds=settings.retry_backoff_base_seconds,
            backoff_max_seconds=settings.retry_backoff_max_seconds,
        )


def abandon_unsent(
    repo: Transitions, settings: OrchestratorSettings, module: ModuleRef, *, cause: str
) -> int:
    """담당 컴포넌트에 닿지 않아 `dispatch_timeout_minutes` 동안 못 보낸 run 을 접음.

    - 전송 불가 시에만 호출. health 실패, 또는 닿았지만 그 모듈을 열지 않는 경우. 닿는데
      밀린 것은 적체이며 고장이 아님
    - 연결 거부는 `Transient` 라 시도로 미집계. 이것만 있으면 컴포넌트가 끝내 뜨지 않을 때
      run 은 `REQUESTED`, Job 은 `RUNNING` 으로 남고 화면 폴링이 멈추지 않음. 그래서 한계를
      횟수가 아니라 시간으로 설정
    - 재시도 없음(`permanent`). 다음 시도도 같은 주소에서 같은 시간을 기다리기 때문. 복구는
      재실행 API 담당
    - 확정 실패는 `close_run` 을 거쳐 Job 까지 닫음

    Args:
        repo: 커밋은 run 마다 이 함수가 수행.
        settings: 타임아웃 · 선점 만료 · 시도 한계 설정.
        module: 대상 모듈.
        cause: run 의 `status_msg` 에 남길 사유.

    Returns:
        접은 대상 run 수.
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
    """`run_stage` 에 넘길 전송 함수(`Work`). 결과는 전송(`None`) 또는 미전송(예외)."""

    def work(batch: Sequence[Run]) -> Iterable[tuple[Run, None | Exception]]:
        # ddl/012: 선점과 전송 사이에 보류가 걸린 건은 미전송. `Transient` 로 돌려주면
        # `run_stage` 가 선점만 풀고 시도로 세지 않음. 이 검사가 없으면 보류 후에도 최대
        # `stale_claim_minutes` 동안 그 Job 의 건이 계속 전송됨 (설계 0003 §4.2).
        held = repo.held_run_ids(batch)
        # ddl/019: 선점 뒤 검수 대기 · 패스로 바뀐 건도 미전송. 이미 `REQUESTED` 가 아니라
        # `release` 는 0행이고 시도로도 미집계.
        moved = repo.not_requested(batch)
        # ddl/020: 배치 중 첫 429 에서 전송 중단. 남은 건은 같은 지연으로 선점만 해제. 바쁜
        # 컴포넌트에 배치 전체를 보내 429 를 반복해 받지 않기 위함.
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
                # DCE 호환: `documents[].uri` 는 폴더, 의미 분석의 `input_uri` 는 현재 run 폴더로
                # 전달. 요청 사본만 변경하며 DB 의 입력 주소와 계보는 앞 단계 산출물 그대로 유지.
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
                # extractor(0.0.2 이상)는 `input_uri` 로 폴더를 받음. 수집 run 의 출력 폴더를
                # 넘기고, 읽을 원본 파일은 `documents` 로 전달.
                if stage.component == "extractor" and not input_uri.endswith("/"):
                    input_uri = input_uri.rsplit("/", 1)[0] + "/"
                if stage.module_nm == "semantic_analysis":
                    input_uri = output_uri
                request = ExecuteRequest(
                    # 위의 예외 외에는 run 의 입력 주소 그대로 전달.
                    input_uri=input_uri,
                    # 산출물 위치는 handler 가 `run_id` 로 계산하며 저장하지 않음. 재시도해도
                    # 같은 위치라 중복 기록에 안전.
                    output_uri=output_uri,
                    # 콜백 신원은 경로의 `run_id` 와 쿼리의 토큰. 토큰은 저장하지 않고 전송 ·
                    # 검증 양쪽에서 계산. `a=` 는 시도 번호이며 토큰이 시도에 묶여 시도 1 의 늦은
                    # 콜백이 시도 2 를 전이시킬 수 없음 (`identity.callback_token` ·
                    # `Transitions.settle`).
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
    """요청의 `parameters` (interface.md §2.2).

    `job.parameters` 에서 다른 단계 전용 키를 빼고, `job_connection_id` 와 `documents` 를 추가.

    목적지로 보내는 단계(`Stage.to_destination`)는 `run.job_connection_id` 가 필수. 배리어가
    run 을 열 때 목적지 사본을 지정하므로 여기서 재조회하지 않음.

    Raises:
        ValueError: Job 이 없거나, 목적지 단계인데 목적지 connection 이 없거나, 읽을 문서를
            정할 수 없음.
    """
    job = repo.job(run.job_id)
    if job is None:
        raise ValueError(f"{run.run_id}: Job 이 없다")
    stage = stage_of(run.component_nm, run.module_nm)
    if stage is not None and stage.to_destination and run.job_connection_id is None:
        # 정상이면 `_open_barrier` 가 이미 걸러야 하는 경우. 그래도 미전송.
        raise ValueError(
            f"{run.run_id}: {run.module_nm} 은 목적지로 보내는 단계인데 목적지 connection 이 없다"
        )
    # 사용자 옵션은 해석 없이 전달. 다른 단계 전용 키(`Stage.own_parameters`)만 제외.
    foreign = OWNED_PARAMETERS - set(stage.own_parameters if stage is not None else ())
    parameters = {key: value for key, value in job.parameters.items() if key not in foreign}
    if run.job_connection_id is not None:
        # 원천에 접속하는 커넥터 단계(`CN-IF-002`)와 목적지로 보내는 단계만 값이 있음.
        # 사용자 키와 겹치면 이 값이 우선. 어느 사본인지는 등록 시 결정되기 때문.
        parameters["job_connection_id"] = run.job_connection_id
    if stage is not None and stage.documents:
        parameters["documents"] = _documents(repo, run)
    return parameters


def _documents(repo: Transitions, run: Run) -> list[dict[str, str]]:
    """이 시도가 읽을 문서 `[{document_id, uri}]` (ddl/014).

    재료는 이 시도의 입력 간선 중 바로 앞 단계에서 온 것. `uri` 는 간선의 `input_uri`(부모가
    보고한 `output_uri`), `document_id` 는 부모를 거슬러 올라간 수집 run 의 `run_id`. 판
    스냅샷 간선은 앞 단계가 아니라 제외. 프리픽스를 훑지 않는 이유는 실패 · 재시도된 run 의
    흔적도 섞여 있기 때문.

    Raises:
        ValueError: 간선 없음. 빈 목록으로 보내면 컴포넌트가 할 일 없이 성공하기 때문.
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
    """사슬에서 이 run 의 바로 앞 단계.

    제안 가져오기는 사슬 밖이지만 읽는 문서가 있어 검토받는 단계의 앞 단계(의미 분석)를 반환.

    Raises:
        ValueError: 첫 단계 또는 판 스냅샷 run.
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
    """의미 분석 전송 전에 Job 의 판(gov.json)을 그 run 폴더로 복사 (ddl/015 · `GV-IF-001`).

    - 판 스냅샷 run 이 없으면 생성하고 이번 건은 미전송. 배포 전에 시작된 Job 이 해당
    - 스냅샷이 열려 있으면 대기 (`Transient`. 선점만 풀고 시도로 미집계)
    - 성공했으면 서버 쪽 복사 후 간선 기록. 계보에 사용한 판이 남음. 재복사해도 결과 동일
    - 실패 · 중단이면 판 없이 전송. 의미 분석은 gov.json 이 없으면 정책 없이 진행 (`DC-IF-001`).
      스냅샷 실패 사유는 그 run 에 기록됨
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
    except Exception as exc:  # noqa: BLE001 — 스토리지 오류. 다음 주기에 재복사
        raise Transient(f"{run.run_id}: gov.json 을 놓지 못했다 — {exc}") from exc
    repo.link_inputs(run, [snapshot])


def _deliver_candidates(
    store: ObjectStore, output_uri: str, documents: Sequence[dict[str, str]]
) -> list[dict[str, str]]:
    """제안 가져오기 전송 전에 문서별 `candidates.json` 을 그 run 폴더로 복사 (`GV-IF-002`).

    governance 는 자기 run 폴더만 읽기 때문에 의미 분석 산출물 옆의 묶음을
    `{run 폴더}/candidates/{document_id}.json` 으로 서버 쪽 복사하고, 반환하는
    `documents[].uri` 를 그 사본으로 교체.

    - 묶음이 없는 문서는 제외(제안 없음). 전부 없으면 빈 목록 전송
    - 복사 실패 시 `Transient`. 선점만 풀고 다음 주기에 재복사. 재복사해도 결과 동일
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
        except Exception as exc:  # noqa: BLE001 — 스토리지 오류. 다음 주기에 재복사
            raise Transient(f"{source}: candidates.json 을 놓지 못했다 — {exc}") from exc
        delivered.append({"document_id": document["document_id"], "uri": target})
    return delivered


def _candidates_of(output_uri: str) -> str:
    """의미 분석 run 의 `candidates.json` 주소. `output_uri` 가 폴더면 그 밑, 파일이면 옆."""
    folder = output_uri if output_uri.endswith("/") else output_uri.rsplit("/", 1)[0] + "/"
    return folder + CANDIDATES_FILENAME


def _open_policy(repo: Transitions, settings: OrchestratorSettings, job_id: int) -> str | None:
    """Job 의 판 스냅샷 run 생성. Job 당 1건. 입력 Job 프리픽스는 `run_id` 계산 재료일 뿐임."""
    return _open(
        repo,
        _module_of(repo, POLICY),
        POLICY,
        job_id=job_id,
        input_uri=uri.job_prefix(settings.s3_bucket, job_id),
    )


# ── ③ run 종료 뒤처리 (콜백 · 회수 · 전송 실패가 호출) ─────────────────


def close_run(
    repo: Transitions, settings: OrchestratorSettings, run: Run, *, completed: bool
) -> None:
    """run 이 terminal 이 된 뒤처리. run 이 terminal 이 되는 모든 경로가 경유. 커밋 안 함.

    - 성공이면 다음 단계 run 생성 (`open_next`)
    - 실패 확정이면 뒤의 첫 배리어(`n-file`) 판정 시도. 실패한 run 은 산출물이 없어 `1-file`
      다음 단계는 열 수 없음. Job 의 마지막 종료 run 이 실패면 배리어를 열 콜백이 없어 Job 이
      다음 단계 없이 닫히기 때문. 바로 다음이 아니라 첫 배리어인 이유는 수집 run 이 마지막으로
      실패할 수도 있기 때문 (보류 · 느린 원천)
    - 제안 가져오기 run 은 성공 · 실패와 무관하게 검토받는 단계의 배리어를 재판정
    - 범위 재수행의 끝 칸(`job.rerun_to_stage`)을 마쳤으면 다음 단계를 열지 않음
    - 마지막에 Job 을 닫음 (`_settle`). 열린 run 이 남아 있으면 조건부 UPDATE 가 0행
    """
    # ddl/019: 범위 재수행의 끝 칸을 마쳤으면 다음 미개방. 멈추는 판정은 여기 한 곳.
    job = repo.job(run.job_id)
    stage = stage_of(run.component_nm, run.module_nm)
    to_stage = job.rerun_to_stage if job is not None else None
    if stage is PROPOSALS:
        # 가져오기가 끝났으므로 검토받는 단계의 배리어를 재판정. 이번에는 결과가 있어 열림.
        # 실패했으면 검수 대기로 열림 (`_review_gate`).
        reviewed = reviewed_stage()
        if not beyond(reviewed, to_stage):
            _open_barrier(repo, settings, run.job_id, reviewed, _module_of(repo, reviewed))
    elif completed:
        if stage is None or not ends_range(stage, to_stage):
            open_next(repo, settings, run)
    else:
        _open_barrier_after_failure(repo, settings, run, to_stage=to_stage)
    # run 이 terminal 이 되는 모든 경로가 여기서 Job 을 닫음 (`OR-101`).
    _settle(repo, run.job_id)


def _settle(repo: Transitions, job_id: int) -> None:
    """Job 을 닫거나 검수 대기로 전환. `settle_job` 의 유일한 호출 지점.

    run 이 terminal 이 되는 경로(`close_run`)와 run 상태를 직접 바꾸는 경로(범위 재수행 ·
    standby · 검토 켜기 · 검수 반려 · 취소)가 모두 경유. 호출 지점이 흩어지면 새 경로 추가 시
    누락을 알 수 없기 때문 (`tests/unit/test_job_closes_on_every_path.py`).
    """
    repo.settle_job(job_id)


def _open_barrier_after_failure(
    repo: Transitions, settings: OrchestratorSettings, run: Run, *, to_stage: str | None = None
) -> str | None:
    """실패 확정된 run 뒤의 첫 배리어 판정 시도. 배리어가 없으면 아무것도 하지 않음.

    범위 재수행의 끝 칸(`to_stage`)을 넘는 배리어는 미개방 (ddl/019).
    """
    stage = next_stage(run.component_nm, run.module_nm)
    while stage is not None and stage.run_type != RunType.N_FILE:
        stage = next_stage(stage.component_nm, stage.module_nm)
    if stage is None or beyond(stage, to_stage):
        return None
    return _open_barrier(repo, settings, run.job_id, stage, _module_of(repo, stage))


def open_next(repo: Transitions, settings: OrchestratorSettings, run: Run) -> str | None:
    """성공한 run 의 다음 단계 run 생성. 생성한 `run_id`, 이미 있거나 미생성이면 `None`.

    - 호출이 아니라 행 생성. 전송은 센서가 행을 선점해 수행
    - 상태는 기본 `REQUESTED`. standby · 검토 설정에 따라 `STANDBY` 또는 패스 (`_open`)
    - 커밋 안 함. 콜백의 전이와 같은 트랜잭션이어야 앞 run 은 끝났는데 다음 run 이 없는
      상태가 생기지 않음

    Raises:
        ValueError: 성공한 run 에 `output_uri` 가 없음.
    """
    stage = next_stage(run.component_nm, run.module_nm)
    if stage is None:
        return None  # 파이프라인 끝
    if not run.output_uri:
        raise ValueError(f"{run.run_id}: 성공인데 output_uri 없음 — 다음 입력을 못 정함")

    module = _module_of(repo, stage)
    if stage.run_type == RunType.N_FILE:
        return _open_barrier(repo, settings, run.job_id, stage, module)

    # 다음 run 의 입력은 앞 run 이 실제로 쓴 위치. 부모가 하나여도 간선은 행으로 기록.
    # `doc_id` 도 이 run 에서 승계. 판 스냅샷 간선은 전송 시점에 붙어 섞이지 않음 (ddl/017).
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
    """`n-file` 단계 run 생성. Job 의 앞 단계가 전부 끝나야 1건 생성 (`OR-204`).

    - 입력이 Job 당 하나라 `run_id` 도 Job 당 하나. 중복 생성은 `ON CONFLICT` 로 무시
    - 판정 전에 단계 잠금. 잠그지 않으면 형제 콜백이 서로의 미커밋 전이를 보지 못해 모두
      `아직 남음` 으로 판정하고 아무도 열지 않음 (`Transitions.lock_stage`). 잠금 키는 바로 앞
      단계라 어느 run 이 판정하든 같은 키 사용
    - 완료 판정은 배리어 앞 단계 전부에 열린 run 이 없을 때. 바로 앞 단계만 보면 수집이
      보류 · 대기 중일 때 추출이 잠시 0건인 순간에 일부 문서만으로 배리어를 열거나(뒤에 끝난
      문서는 `ON CONFLICT` 로 누락) 성공 0건으로 Job 을 FAILED 로 닫기 때문 (Job 137 사례)
    - 앞 단계 성공 run 이 없거나 목적지 단계에 목적지가 없으면 사유를 남기고 Job 을 닫음
    """
    index = PIPELINE.index(stage)
    previous = PIPELINE[index - 1]
    previous_module = _module_of(repo, previous)
    repo.lock_stage(job_id, previous_module.module_id)
    upstream = [_module_of(repo, s).module_id for s in PIPELINE[:index]]
    if repo.open_in_modules(job_id, upstream) > 0:
        return None  # 아직 남음. 마지막으로 끝나는 run 이 다시 판정
    # 부모는 앞 단계에서 성공한 run 전부. 각각 간선으로 기록.
    parents = repo.completed_runs_in_stage(job_id, previous_module.module_id)
    if not parents:
        # 앞 단계까지 성공한 문서 없음. 빈 입력으로 다음 단계를 열거나 DONE 으로 닫지 않고
        # 사유를 남겨 닫음.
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
            return None  # 가져오기 미완료. 끝나면 `close_run` 이 다시 호출
        hold = verdict

    # 접속 정보는 목적지 단계(`to_destination`)만 가짐. 나머지 배리어 단계는 내부 스토리지를
    # 읽으므로 `None` 이 정상.
    destination = repo.destination_of(job_id) if stage.to_destination else None
    if stage.to_destination and destination is None:
        # 건너뛰지 않고 Job 을 닫음 (`OR-203`). 팩을 만들고 보내지 않으면 화면은 `DONE` 인데
        # 고객은 받은 것이 없기 때문.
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
    """검토받는 단계의 개방 판정. `None` 은 대기, 아니면 `STANDBY`(검수 대기)로 열지 여부.

    - 가져오기 run 이 없으면 생성하고 대기. 입력은 앞 단계 컴포넌트의 프리픽스, 부모는 앞
      단계의 성공 run. 읽을 문서는 간선으로 결정 (`_documents`)
    - 앞 단계가 마지막 가져오기보다 나중에 끝났으면 지난 제안이라 새 시도를 열고 대기. 범위
      재수행이 의미 분석을 다시 돌린 경우가 해당. 관계 분석부터 재수행하면 앞 단계가 그대로라
      재가져오기 없음. 재수행 시작 시각과 비교하지 않는 이유는 같은 요청 안에서 연 가져오기도
      그 시각보다 앞서 기록되어 끝날 때마다 다시 열리기 때문
    - 가져오기가 열려 있으면 대기
    - 성공이면 새 후보(`status_msg` 의 `created`)가 0이 아닐 때만 검수 대기. 읽을 수 없으면
      검수 대기
    - 실패 · 중단이면 검수 대기. 무엇이 등록됐는지 사람이 확인해야 하기 때문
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
    """끝난 가져오기의 생성 이후에 끝난 앞 단계 run 존재 여부. 참이면 새 제안이 있음."""
    if latest.status not in RUN_TERMINAL or latest.created_at is None:
        return False
    return any(p.completed_at is not None and p.completed_at > latest.created_at for p in parents)


def _created(run: Run) -> int | None:
    """가져오기가 새로 만든 후보 수 (`status_msg` 의 `created`). 읽을 수 없으면 `None`.

    `None` 은 0 과 다름. 알 수 없으면 검수 대기로 열기 때문 (interface.md `GV-IF-002`).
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

    - 목적지 단계(`to_destination`): 봉인 run 이 콜백으로 보고한 번들 파일. 봉인 단계가 다른
      이름으로 썼을 수 있어 계산하지 않고 보고값 사용. 보고값이 없을 때만 계산값
      (`uri.bundle_uri`)
    - 문서 단계(`documents`): 앞 단계 컴포넌트의 프리픽스. 읽을 문서는 `documents` 가 결정
    - 그 밖: Job 프리픽스. 읽을 파일은 컴포넌트가 결정 (`OR-204`). 실제 입력은 간선에 기록
    """
    if stage.to_destination:
        (bundle,) = parents  # 봉인 단계는 Job 당 1건. 둘 이상이면 표가 바뀐 것
        return bundle.output_uri or uri.bundle_uri(settings.s3_bucket, job_id)
    if stage.documents:
        # 부모가 모두 같은 단계라 컴포넌트는 하나.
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
    """`run_id` 를 계산해 run 1건을 생성하고 부모 간선 기록. 새로 열지 않았으면 `None`.

    `run_id` 는 Job · 모듈 · `job_connection_id` · `input_uri` 로 계산. `job_connection_id` 는
    접속 정보를 쓰는 단계만 채우며, 같은 입력이라도 목적지가 다르면 다른 run. `doc_id` 는
    `1-file` 단계만 앞 run 의 값으로 채움 (ddl/017).

    열린 자식의 간선은 행 생성 여부와 무관하게 기록. 배리어의 형제 콜백이 같은 자식을 두 번
    열면 두 번째는 행이 생기지 않지만(`ON CONFLICT`) 그 사이 성공한 부모가 있을 수 있기 때문.
    간선도 `ON CONFLICT` 라 중복 기록 없음. 끝난 자식의 계보는 당시 입력 유지.

    도착한 칸의 설정에 따른 분기 (ddl/019 · ddl/023, 설계 0008 §3.4 · §3.5):

    - pass standby: 컴포넌트를 부르지 않고 기존 결과를 채택한 시도를 넣고 바로 다음 단계로
      진행 (`_pass`). 검토가 같이 걸려도 pass 우선. 건너뛴 칸에는 검토할 새 결과가 없기 때문
    - hold standby 또는 `hold` 지정(제안 가져오기가 새 후보를 만듦): `STANDBY` 로 생성
    - 검토(`review_stages`): 칸의 첫 단계만 `STANDBY` 로 생성. `package` 는 봉인 앞에서만
      멈추고 발행은 이어서 진행
    - 범위 재수행 중이고 기존 run 의 최신 시도가 재수행 시작 전에 생성됐으면 지난 결과로 보고
      같은 run_id 에 새 시도를 생성(덮어쓰기). 판 스냅샷은 재수행하지 않음 (설계 0008 결정 4)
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
        if child is None:  # pragma: no cover — 방금 INSERT 했거나 이미 있던 행
            raise RuntimeError(f"{rid}: 열었는데 읽히지 않는다")
        if child.status not in RUN_TERMINAL:
            repo.link_inputs(child, parents)
    return rid if created else None


def _under_review(job: Job | None, stage: Stage) -> bool:
    """검토가 걸린 칸의 첫 단계 여부 (ddl/023)."""
    if job is None or stage.stage_id not in job.review_stages:
        return False
    return stages_of(stage.stage_id)[0] is stage


def _stale(existing: Run, job: Job | None, stage: Stage) -> bool:
    """범위 재수행 중 이 run 의 최신 시도가 재수행 시작 전 결과인지 여부. 참이면 다시 열 대상.

    칸이 없는 사슬 밖 단계는 다시 열지 않음. Job 의 첫 판을 계속 쓰기 때문 (설계 0008 결정 4).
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
    """pass 칸 도착 처리. 그 문서의 기존 성공 결과를 채택한 시도를 넣고 바로 다음 단계 진행.

    - 열린 시도가 있거나 이번 재수행에서 이미 넣은 run 이면 아무것도 하지 않음
    - 채택 대상은 그 문서(`doc_id`)의 이 단계 최신 성공 시도
    - 결과가 없으면(요청 검사 뒤에 사라진 경우) 그 문서만 `FAILED` 로 닫음
    - 컴포넌트와 센서를 거치지 않고 이 트랜잭션 안에서 `close_run` 까지 수행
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
    """단계의 카탈로그 모듈.

    Raises:
        ValueError: 카탈로그에 없음. `migrate` 미실행이 원인.
    """
    module = repo.module(stage.component_nm, stage.module_nm)
    if module is None:
        raise ValueError(
            f"카탈로그에 없는 단계: {stage.component_nm}/{stage.module_nm} — "
            "`python -m src migrate` 를 돌린다"
        )
    return module


# ── ④ 재개 (재실행 API · 엔진 백필) ───────────────────────────────────


@dataclass(frozen=True, slots=True)
class Reopened:
    """`reopen_stage` 의 처리 결과."""

    #: 새 시도(`REQUESTED`)를 연 `FAILED` run 수.
    reopened: int = 0
    #: 앞 단계는 끝났는데 자식이 없어 새로 연 run 수.
    opened: int = 0
    #: 새 시도를 열지 않은 run 수. 이번에 새로 연 run 도 포함됨.
    skipped: int = 0
    #: 연 run 이 그 단계의 보류에 걸려 선점되지 않는 상태인지 여부.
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
    """단계 하나의 끊긴 run 을 다시 엶. 커밋은 호출자 담당.

    - 빠진 run 생성(`_open_missing`), `FAILED` run 에 새 시도(`retry_failed`). 하나라도 열었으면
      `settle_job` 이 나중에 닫을 수 있게 Job 을 다시 `RUNNING` 으로 전환(`resume_job`)
    - 성공한 run 은 재계산하지 않음. 재계산은 새 Job 으로 처리 (ddl/009)
    - `ABORTED` 는 제외. 사람이 접은 run 이기 때문. 복구는 `retry_run` 과 범위 재수행 담당
    - 연 주체 기록은 엔진 백필이면 `backfill_engine_run_id`, 재실행 API 면 `reopened_by`

    Raises:
        ValueError: 모르는 Job 이거나 `DRAFT` · `CANCELED` Job.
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
        # 연 run 이 있으면 Job 도 다시 열어야 `settle_job` 이 나중에 닫을 수 있음.
        repo.resume_job(job_id)
    held = bool(opened or reopened) and any(
        h.module_id is None or h.module_id == module.module_id for h in repo.holds(job_id)
    )
    return Reopened(reopened=reopened, opened=opened, skipped=skipped, held=held)


def _open_missing(
    repo: Transitions, settings: OrchestratorSettings, job_id: int, stage: Stage, runs: list[Run]
) -> int:
    """앞 단계 성공 run 중 이 단계 자식이 없는 것에 대해 콜백과 같은 방식으로 run 생성.

    1단계는 부모가 없어 대상 아님. 1단계 run 은 등록 시 생성되기 때문. 생성한 수 반환.
    """
    if stage == PIPELINE[0]:
        return 0
    previous = PIPELINE[PIPELINE.index(stage) - 1]
    parents = repo.completed_runs_in_stage(job_id, _module_of(repo, previous).module_id)
    if not parents:
        return 0
    if stage.run_type == RunType.N_FILE:
        # 배리어는 부모 하나로 판정. Job 당 1건이라 나머지는 `ON CONFLICT` 로 무시되기 때문.
        return 0 if runs else int(open_next(repo, settings, parents[0]) is not None)
    fed = {r.input_uri for r in runs}
    return sum(
        1
        for parent in parents
        if parent.output_uri not in fed and open_next(repo, settings, parent) is not None
    )


# ── ⑤ 만료 회수 ─────────────────────────────────────────────────────


def run_sweep() -> int:
    """실행 타임아웃이 지나도 콜백이 없는 run 회수. 회수한 건수 반환.

    - 콜백 유실을 복구하는 유일한 장치. 폴링이 없어 이것이 돌지 않으면 그 run 은 멈춘 채
      남고 화면에도 드러나지 않음. 열린 run 수가 관측 대상인 이유
    - 재전송 코드는 별도로 없음. `fail()` 이 한계 안이면 다음 시도 행을 생성하고 그 행이
      곧 전송 대기열
    - 타임아웃은 시도로 집계. 그렇지 않으면 끝나지 않는 run 이 무한히 재시도되기 때문
    - 한계는 모듈별 (`settings.timeout_for`, 설계 0008 R4)
    """
    settings = OrchestratorSettings()
    swept = 0
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        # 카탈로그에 없는 모듈은 전역 한계(`execute_timeout_minutes`) 적용.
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


# ── ⑥ 범위 재수행 · standby · 검수 (ddl/019 · ddl/023, 설계 0008 §3) ─────


class Refused(Exception):
    """요청 거절. API 가 `status` 를 응답 코드로 사용.

    거절 시 변경 사항은 호출자가 롤백. `extra` 는 응답 본문에 함께 싣는 근거
    (칸 · 결과 없는 문서 등).
    """

    def __init__(self, status: int, detail: str, **extra: object) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
        self.extra = extra


@dataclass(frozen=True, slots=True)
class RerunStarted:
    """`rerun_range` 의 처리 결과. run 을 연 것까지이며 전송은 센서 담당."""

    from_stage: str
    to_stage: str
    #: from 칸에서 새 시도를 열었거나(덮어쓰기), 새로 열었거나, 패스한 run 수.
    reopened: int
    #: 앞 단계 결과가 없어 이번에 돌지 않는 run 수. `1-file` 에서 일부 문서만 성공한 경우.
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
    """수행된 Job 의 `from_stage` ~ `to_stage` 칸을 이어서 재수행. 커밋은 호출자 담당.

    - 같은 run_id 에 새 시도(`attempt_seq + 1`) 생성. 산출물 위치가 같아 덮어씀
    - 입력은 이 Job 안의 from 바로 앞 단계 최신 성공 결과. from 이 수집이면 등록 대상
    - `to_stage` 를 마치면 다음 단계 미개방(`close_run`). 판 스냅샷은 재수행하지 않음
    - 검수 대기 Job 은 대기 칸 앞까지만 허용 (`_refuse_range_over_review`)
    - 실행 중 Job 은 완료된 한 칸만 재수행 (`_rerun_completed_stage`). 원래 진행 범위 유지
    - 검사를 모두 마친 뒤에 기록. 다만 `_rerun_completed_stage` 는 기록 중에도 거절할 수 있어
      호출자의 롤백이 필요

    Raises:
        Refused: 범위 · Job 상태 · 앞 단계 결과 · pass 대상 결과 · 목적지 검사 실패.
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

    # 범위 안 pass 칸에 도착할 문서마다 채택할 결과가 있어야 함 (결정 2026-10-26).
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
    if started_at is None:  # pragma: no cover — 위 검사 이후 상태가 바뀐 경우만 해당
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
    # 범위 전체가 패스로 끝났으면 열린 run 이 없어 여기서 Job 을 닫음.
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
    """실행 중 Job 에서 완료된 칸 하나를 재수행. 기존 진행 범위와 후속 결과는 유지.

    - Job 의 run 을 잠근 뒤 상태 재확인
    - 칸의 모든 run 이 `COMPLETED` 이고 `output_uri` 가 있어야 함. pass 설정 칸은 거절
    - 앞 단계(관계 분석 이후 칸이면 제안 가져오기 포함)에 열린 run 이 있으면 거절
    - 후속 단계(의미 분석까지의 칸이면 제안 가져오기 포함)가 전송 · 처리 중이면 거절
    - 새 시도는 이전 시도의 입력 간선을 복사. hold standby 칸이면 `STANDBY` 로 생성

    Raises:
        Refused: 위 조건 위반, 또는 그 사이 다른 시도가 열림. 앞서 연 시도는 호출자가 롤백.
    """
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
    # `rerun_to_stage` · `rerun_started_at` 은 원래 진행의 범위라 한 칸 재수행으로 덮지 않음.
    _settle(repo, job.job_id)
    return RerunStarted(stage_id, stage_id, len(targets), 0, started)


def _refuse_range_over_review(repo: Transitions, job: Job, to_index: int) -> None:
    """검수 대기 Job 의 재수행 범위 검사.

    대기 중인 run 에는 새 시도를 열 수 없어 범위는 첫 대기 칸 앞까지만 허용. 대기 칸에 닿는
    범위 재수행이 이미 있으면 거절. `rerun_to_stage` 를 덮어쓰면 그 범위의 끝 칸이 사라져
    승인 뒤 범위 밖 칸까지 진행되기 때문.

    Raises:
        Refused: 범위가 대기 칸에 닿거나, 대기 칸에 닿는 범위 재수행이 진행 중.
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
    if waiting is None:  # pragma: no cover — Job 이 STANDBY 면 대기 run 이 존재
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
    """수집 run 하나를 다시 엶. 1단계는 부모가 없어 `open_next` 를 거치지 않기 때문에 별도 처리.

    pass standby 칸이면 기존 결과를 채택(`_pass`). 연 `run_id`, 열지 않았으면 `None`.
    """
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
    """칸에 도착할 수 있는 문서. 바로 앞 단계에서 성공한 문서, 첫 칸이면 등록된 문서 전부."""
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
    """칸의 standby 설정 변경. 변경 후 standby 칸 목록 반환. 커밋은 호출자 담당.

    - pass 칸을 켤 때 도착할 문서 중 기존 결과가 없는 것이 있으면 거절 (409)
    - 켜면 hold 칸은 대기열(`REQUESTED`)을 `STANDBY` 로 이동, pass 칸은 대기열의 시도를
      채택(`COMPLETED`)으로 닫고 다음 단계로 진행. 이미 보낸 run 은 끝까지 수행
    - 끄면 이후 도착분부터 그대로 실행. 이미 검수 대기인 run 은 승인 · 반려로만 이동

    Raises:
        Refused: 모르는 칸 · Job (404), 또는 pass 대상 결과 없음 (409).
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
        if adopt is None:  # pragma: no cover — 위의 검사가 차단
            continue
        closed = repo.pass_requested(run, adopt)
        if closed is not None:
            close_run(repo, settings, closed, completed=True)
    return stages


def set_review(repo: Transitions, job_id: int, stage_id: str, *, on: bool) -> tuple[str, ...]:
    """칸의 검토 설정 변경 (ddl/023). 변경 후 검토 칸 목록 반환. 커밋은 호출자 담당.

    - 켜면 그 칸의 첫 단계에 도착하는 run 이 `STANDBY` 로 열림. 첫 단계 대기열(`REQUESTED`)도
      `STANDBY` 로 이동. 이미 보낸 run 은 끝까지 수행
    - 끄면 이후 도착분부터 그대로 실행. 이미 검수 대기인 run 은 승인 · 반려로만 이동

    Raises:
        Refused: 모르는 칸 · Job (404), 또는 첫 칸(`ingest`) 지정 (422). 첫 칸은 검토할 앞 칸
            결과가 없기 때문.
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
    """칸에 남은 검수 대기(`STANDBY`) run 수."""
    modules = _stage_modules(repo, job_id, stage_id)
    return len(repo.runs_in_status(job_id, modules, RunStatus.STANDBY))


def approve_stage(
    repo: Transitions, job_id: int, stage_id: str, *, run_ids: Sequence[str] | None = None
) -> int:
    """검수 승인. 칸의 `STANDBY` run 을 대기열(`REQUESTED`)로 이동하고 승인한 수 반환.

    커밋은 호출자 담당. 범위 재수행의 끝 칸보다 뒤 칸을 승인하면 원래 진행의 재개라 끝 칸
    표시를 해제. 유지하면 승인한 칸이 끝나도 다음 칸이 열리지 않기 때문. 그 재수행이 아직
    실행 중이면 입력을 덮어쓰는 중이라 거절.

    `run_ids` 지정 시 그 run 만 승인 (ddl/023). 칸의 검수 대기가 아닌 run 이 섞이면 거절.

    Raises:
        Refused: 모르는 칸 · Job, 범위 재수행 진행 중, 또는 승인 대상 불일치.
    """
    modules = _stage_modules(repo, job_id, stage_id)
    job = repo.job(job_id)
    if job is None:  # pragma: no cover — `_stage_modules` 가 차단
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
    """검수 반려. 칸의 `STANDBY` run 을 `ABORTED` 로 접고 반려한 수 반환. 커밋은 호출자 담당.

    다음 단계는 열지 않음. 열린 run 이 없어지면 Job 은 `DONE`.

    `run_ids` 지정 시 그 run 만 반려 (ddl/023). `1-file` 단계에서는 그 문서만 빼고 진행.
    `cancel_run` 과 같은 뒤처리라 마지막 열린 run 이었으면 뒤의 첫 배리어가 나머지 문서로
    열림. `n-file` 단계는 run 이 곧 칸이라 칸 반려와 동일.

    Raises:
        Refused: 모르는 칸 · Job, 또는 반려 대상 불일치.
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
    """요청이 지정한 run. 중복 제거 · 순서 유지. 미지정이면 `None`(칸 전체)."""
    return None if run_ids is None else list(dict.fromkeys(str(r) for r in run_ids))


def _check_moved(moved: int, picked: Sequence[str] | None, stage_id: str) -> None:
    """옮긴 수와 요청의 일치 검사. 0건이거나 불일치면 `Refused`. 롤백은 호출자 담당."""
    if moved == 0:
        raise Refused(409, f"{stage_id} 에 검수 대기(STANDBY) run 이 없다")
    if picked is not None and moved != len(picked):
        raise Refused(
            409,
            f"{stage_id} 의 검수 대기(STANDBY)가 아닌 run 이 섞였다 —"
            f" 요청 {len(picked)}건 중 {moved}건만 해당",
        )


def _stage_modules(repo: Transitions, job_id: int, stage_id: str) -> list[int]:
    """칸을 이루는 모듈 ID. 모르는 칸 · Job 이면 `Refused`(404)."""
    if not stages_of(stage_id):
        raise Refused(404, f"모르는 단계: {stage_id!r}")
    if repo.job(job_id) is None:
        raise Refused(404, "모르는 job")
    return [_module_of(repo, stage).module_id for stage in stages_of(stage_id)]


def cancel_job(repo: Transitions, job_id: int, *, cancelled_by: str | None = None) -> int:
    """Job 취소. 열린 run 을 전부 `ABORTED` 로 접고 접은 수 반환. 커밋은 호출자 담당.

    - 컴포넌트에는 취소를 보내지 않음 (설계 0008 §5A). 이미 보낸 run 은 컴포넌트가 끝까지
      처리하며, 그 콜백은 200 `already` 로 받고 결과는 버림
    - 다음 단계는 열지 않음. 열린 run 이 없어져 Job 은 `DONE`. 재개는 범위 재수행
      (`rerun_range`)이나 run 재시도(`retry_run`)가 취소한 run 에 새 시도를 여는 방식
    - 단계 하나만 접는 취소는 두지 않음. 앞 단계 콜백이 곧 다시 열기 때문. 단계를 멈추려면
      hold standby 사용

    Raises:
        Refused: 모르는 Job (404), 또는 `RUNNING` · `STANDBY` 가 아닌 Job (409).
    """
    job = repo.job(job_id)
    if job is None:
        raise Refused(404, "모르는 job")
    if job.status not in (JobStatus.RUNNING, JobStatus.STANDBY):
        raise Refused(409, f"진행 중이 아니다 — 지금 상태: {job.status.value}")
    aborted = repo.abort_open_runs(job_id, reason=f"사용자 취소 — {cancelled_by or '사용자'}")
    _settle(repo, job_id)
    return aborted


# ── ⑦ run 단건 취소 · 재시도 ────────────────────────────────────────
#
# 문서 하나가 run 하나인 `1-file` 단계만 대상. `n-file` 단계는 run 이 곧 단계라 단계 단위
# 조작(보류 · 검수 · 단계 재실행 · 범위 재수행)으로 처리.


def _document_run(repo: Transitions, run_id: str) -> tuple[Run, Stage]:
    """단건으로 다룰 수 있는 run 과 그 단계. 아니면 `Refused`."""
    # 경로에서 온 값. UUID 가 아니면 DB 캐스팅 오류가 나므로 404 로 응답.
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
    """run 한 건을 `ABORTED` 로 접고 접기 전의 run 반환. 커밋은 호출자 담당.

    - `cancel_job` 과 같은 규칙. 컴포넌트에 취소를 보내지 않으며 이미 보낸 run 의 콜백은
      200 `already` 로 받고 결과는 버림
    - 그 문서만 빼고 진행. 실패 확정과 같은 뒤처리(`close_run`)라 이 run 이 단계의 마지막
      열린 run 이었으면 뒤의 첫 배리어가 나머지 문서로 열림
    - 열린 run 이 없어지면 Job 을 닫음

    Raises:
        Refused: 모르는 run, `n-file` run, 진행 중이 아닌 Job, 또는 열린 run 이 아님.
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
    """`FAILED` · `ABORTED` run 한 건에 새 시도 생성. 보류에 걸렸으면 `True`. 커밋은 호출자 담당.

    - 같은 run_id 에 `attempt_seq + 1`. 산출물 위치는 같고 재시도 횟수는 새로 집계
    - 보낸 뒤 접은 run 은 컴포넌트가 아직 처리 중일 수 있어 그동안 거절. 옛 시도와 새 시도가
      같은 위치에 함께 쓰기 때문. 콜백이 오거나 실행 타임아웃이 지나면 허용
    - 닫힌 Job(`DONE` · `FAILED`)과 검수 대기 Job 은 다시 `RUNNING`
    - 이미 열린 뒤 단계(관계 분석 · 패키징)는 재실행하지 않음. 이 문서를 거기까지 반영하려면
      범위 재수행 사용

    Raises:
        Refused: 모르는 run, `n-file` run, `DRAFT` · `CANCELED` Job, 상태 불일치, 또는 접은
            시도가 처리 중일 수 있음.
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
    # 연 run 이 있으면 Job 도 다시 열어야 `settle_job` 이 나중에 닫을 수 있음.
    repo.resume_job(run.job_id)
    repo.wake_job(run.job_id)
    return any(h.module_id is None or h.module_id == run.module_id for h in repo.holds(run.job_id))


#: 화면 칸 순서. 범위 검사가 칸 이름으로 범위를 자를 때 사용.
SCREEN_STAGE_ORDER: tuple[str, ...] = tuple(dict.fromkeys(s.stage_id for s in PIPELINE))


# ── 도우미 ──────────────────────────────────────────────────────────


def _in_flight(repo: Transitions, stage: Stage, zombie_minutes: int | None = None) -> int:
    """단계의 한도 키(`Stage.component`)를 공유하는 모든 모듈의 처리 중 수 (설계 0008 R1).

    한도는 컴포넌트 키(`dce` · `packager` 등)로 읽으며 그 키는 `.env` 주소 한 줄, 즉 컨테이너
    하나. 모듈별로 세면 의미 분석 · 관계 분석(봉인 · 발행)이 각자 한도만큼 보내 컨테이너에
    한도의 두 배가 몰리기 때문에 집계 단위를 한도 키에 맞춤.
    """
    module_ids = [
        module.module_id
        for other in (*PIPELINE, *SIDE_STAGES)
        if other.component == stage.component
        and (module := repo.module(other.component_nm, other.module_nm)) is not None
    ]
    if zombie_minutes is None:
        return repo.open_count_in(module_ids)
    # ddl/021: 취소했지만 컴포넌트가 아직 처리 중일 수 있는 run(실행 타임아웃 이내)도 집계.
    return repo.open_count_in(module_ids, zombie_minutes=zombie_minutes)


def has_work(component_nm: str, module_nm: str) -> bool:
    """단계에 지금 보낼 run 이 있는지 여부. 센서의 런 생성 기준.

    대기열이 비었거나 컴포넌트가 in-flight 상한까지 처리 중이면 거짓. 매 틱 빈 런이 쌓이면
    런 이력에서 실제로 실행된 것을 구분할 수 없기 때문.
    """
    stage = stage_of(component_nm, module_nm)
    if stage is None:
        return False
    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        module = repo.module(component_nm, module_nm)
        if module is None:
            return False  # migrate 전이라 카탈로그 없음. 런을 띄워도 실패
        # 상한까지 처리 중이면 런을 띄워도 0건 선점으로 끝남. `run_submit` 의 건수 계산과 동일.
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
    """`start_jobs` 의 대상 Job 존재 여부. `activate_jobs` 센서의 런 생성 기준."""
    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        return bool(repo.jobs_to_activate(limit=1) or repo.jobs_without_runs(limit=1))


def _component_url(settings: OrchestratorSettings, stage: Stage) -> str:
    """단계 담당 컴포넌트의 주소 (`.env` 의 `ARDP_<컴포넌트>_URL`).

    Raises:
        ValueError: 주소 미설정.
    """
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
