"""오케스트레이터가 «듣는» 문 (:3071)

    POST /callback/{run_id}?t=…   OR-IF-001      POST /jobs                  OR-IF-003
    GET  /health                  OR-IF-002      POST /jobs/{job_id}/start   OR-IF-004
    GET  /jobs/{job_id}           OR-IF-005      GET  /runs/{run_id}         OR-IF-006

- `/execute` 는 열지 않음 — 오케스트레이터가 «보내는» 자리이지 받는 자리가 아님
- Dagster 와 다른 프로세스. 이 파일은 `dagster` 를 import 안 함 (`test_03`)
- 응답 코드가 컨테이너에게 지시 — 200: 끝(이미 끝난 run 도 200) · 404: 재시도 금지 ·
  422: 자리 밖 · 5xx: 재시도. **이미 끝난 run 에 4xx 를 주면 무한히 두드림**
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from ardp.app.orchestrator.adapters.protocol import CallbackResult
from ardp.app.orchestrator.adapters.transitions import Transitions, connect
from ardp.app.orchestrator.settings import OrchestratorSettings
from ardp.app.orchestrator.stages import external
from ardp.app.orchestrator.stages.table import PIPELINE
from ardp.app.orchestrator.state import JobFile, PipelineRun, RunStatus
from ardp.app.orchestrator.uri import MalformedUri, from_http, under
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

COMPONENT = "ardp-app-orchestrator"

#: 요청 1건이 쓰는 저장소를 여는 자리.
#: **테스트가 «DB 없이» 규약을 확인하는 자리**이기도 함 —
#: 중복 콜백이 두 번 전이하지 않는지는 Postgres 없이도 검사 가능해야 함.
RepoFactory = Callable[[], Any]

#: 아직 run 이 하나도 없는 단계의 표시. 저장하지 않고 조회 때 만듦 (`OR-206`).
PENDING = "PENDING"


class CallbackBody(BaseModel):
    """§2.2 의 콜백 본문.

    - **모르는 필드는 통과** (`extra="allow"`). 필드를 더하는 일이 곧 다운타임이면 안 됨
    - `note` 는 계약의 「필요정보 기록」. 모양을 안 정했으므로 타입을 강제하지 않음
    """

    model_config = ConfigDict(extra="allow")

    success: bool
    output_uri: str | None = None
    component_version: str | None = None
    model_version: str | None = None
    error: str | None = None
    note: Any = None


class JobFileIn(BaseModel):
    """Job 생성이 받는 대상 원장 1줄.

    - `ordinal` 은 **`run_id` 재료.** job 안에서 고정이어야 하므로 부르는 쪽이 정함
    - 크기·수정시각·커넥션은 **안 받는다** — `ardp-connector` 의 scan 결과이고,
      `scan_file_id` 포인터로 그쪽에 물어본다 (남의 개념을 복사하지 않음)
    """

    ordinal: int
    source_uri: str
    source_version: str
    scan_file_id: int | None = None


class JobIn(BaseModel):
    """`POST /jobs` 본문 (`OR-IF-003`).

    `parameters` 는 컴포넌트의 `parameters` 로 **그대로** 넘어감 (§2.2).
    `destination_connection_id` · `domain_code` 가 여기 담긴다 —
    둘 다 «남의» 어휘라 우리 컬럼으로 박지 않는다.
    """

    title: str
    parameters: dict = Field(default_factory=dict)
    files: list[JobFileIn] = Field(default_factory=list)


def create_app(
    settings: OrchestratorSettings | None = None,
    *,
    repo_factory: RepoFactory | None = None,
) -> FastAPI:
    config = settings or OrchestratorSettings()
    open_repo = repo_factory or _postgres_repo(config.pg_dsn)
    app = FastAPI(title="ardp-app-orchestrator", version="0.1.0")

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """자기 자신만 말함. 뒤쪽을 모아 보여주면 우리 건강이 남의 건강에 묶임."""
        return {"status": "ok", "component": COMPONENT, "component_version": app.version}

    # ── 콜백 (`OR-IF-001`) ───────────────────────────────────────────

    @app.post("/callback/{run_id}", tags=["callback"])
    def callback(run_id: str, body: CallbackBody, t: str = "") -> Any:
        result = CallbackResult.from_payload(body.model_dump())
        with open_repo() as repo:
            run = repo.run(run_id)
            #: **「없다」와 「틀렸다」를 구분해 주지 않음** — 구분하면 `run_id` 존재
            #: 여부가 새어 나가고, `run_id` 는 재료 넷만 알면 계산 가능함.
            #: `compare_digest` 인 이유는 앞자리부터 맞혀 보는 것을 막기 위함.
            if run is None or not secrets.compare_digest(run.callback_token or "", t):
                return _refuse(404, "모르는 run")

            result_uri = result.output_uri
            if result_uri:
                try:
                    #: 컨테이너는 HTTP 주소로 답함. 접어서 `s3://` 로 저장하고,
                    #: 접는 김에 **우리가 준 자리 밑인지** 확인.
                    result_uri = from_http(result_uri, config.s3_filer_url)
                except MalformedUri as exc:
                    return _refuse(422, str(exc))
                if not under(run.output_uri, result_uri):
                    return _refuse(
                        422,
                        f"우리가 준 자리 밖: {result_uri} (자리: {run.output_uri})",
                    )
            elif result.success:
                return _refuse(422, "성공인데 output_uri 없음 — 산출물 위치를 못 적음")

            outcome, settled = repo.settle(
                run_id,
                success=result.success,
                result_uri=result_uri,
                component_version=result.component_version,
                model_version=result.model_version,
                error=result.error,
                note=result.note,
                max_attempt=config.max_attempt_count,
            )
            if outcome == "not_found":
                return _refuse(404, "모르는 run")

            #: **다음 단계 run 을 «같은 트랜잭션»에서 생성.**
            #: 나뉘면 앞 run 은 끝났는데 다음 run 이 없는 자리가 생기고,
            #: 그 대상은 조용히 멈춤 — 아무도 모르는 실패.
            if outcome == "completed" and settled is not None:
                settled.result_uri = result_uri
                _advance(repo, config, settled)
            elif outcome == "failed" and settled is not None:
                #: `FAILED` 로 «확정»된 경우에만 Job 이 닫힘. 한계 안이면 `REQUESTED` 로
                #: 돌아가 있으므로 `settle_job` 의 조건부 UPDATE 가 0행.
                repo.settle_job(settled.job_id)
            repo.commit()

        #: `already` 도 200 — 위 모듈 주석 참고.
        return {"ok": True, "outcome": outcome}

    # ── Job (`OR-IF-003` ~ `OR-IF-006`) ──────────────────────────────

    @app.post("/jobs", status_code=201, tags=["job"])
    def create_job(body: JobIn) -> Any:
        """Job 을 `DRAFT` 로 만듦. **자동으로 안 돌림** — 시작은 별도 호출."""
        with open_repo() as repo:
            job_id = repo.create_job(
                title=body.title,
                parameters=body.parameters,
                files=[
                    JobFile(
                        job_file_id=0,  # DB 가 발급
                        job_id=0,  # `create_job` 이 채움
                        ordinal=f.ordinal,
                        source_uri=f.source_uri,
                        source_version=f.source_version,
                        scan_file_id=f.scan_file_id,
                    )
                    for f in body.files
                ],
            )
            repo.commit()
        #: `file_count` 는 우리가 방금 넣은 원장 건수다 — 컬럼을 읽은 값이 아니다.
        return {"job_id": job_id, "status": "DRAFT", "file_count": len(body.files)}

    @app.post("/jobs/{job_id}/start", tags=["job"])
    def start_job(job_id: int) -> Any:
        """`DRAFT` → `RUNNING`. 실제 run 생성은 `activate_jobs` 센서가 함.

        여기서 run 을 만들지 않는 이유 — 화면 요청 1건이 10만 행 INSERT 를
        기다리게 됨. 상태만 옮기고 대기열(=행 없음)을 센서가 집어감.
        """
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            if not repo.start_job(job_id):
                return _refuse(409, f"시작할 수 없다 — 지금 상태: {job.status.value}")
            repo.commit()
        return {"job_id": job_id, "status": "RUNNING"}

    @app.get("/jobs/{job_id}", tags=["job"])
    def read_job(job_id: int) -> Any:
        """Job 1건 + **5단계 진행**. 진행은 저장하지 않고 여기서 만듦."""
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            counts = repo.stage_counts(job_id)
        return {
            "job_id": job.job_id,
            "title": job.title,
            "status": job.status.value,
            "file_count": job.file_count,
            "parameters": job.parameters,
            #: **컬럼이 아니라 질의 결과** — deliver run 의 result_uri 다.
            "delivered_uri": job.delivered_uri,
            "error": job.error,
            "pipeline": _progress(counts),
        }

    @app.get("/jobs/{job_id}/runs", tags=["job"])
    def read_job_runs(
        job_id: int, component_id: str | None = None, status: str | None = None
    ) -> Any:
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            runs = repo.runs_of_job(job_id, component_id=component_id, status=status)
        return {"job_id": job_id, "runs": [_run_row(r) for r in runs]}

    @app.get("/runs/{run_id}", tags=["job"])
    def read_run(run_id: str) -> Any:
        """run 1건 + 계보. 계보 정본은 `pipeline_run_event` 다."""
        with open_repo() as repo:
            run = repo.run(run_id)
            if run is None:
                return _refuse(404, "모르는 run")
            events = repo.events(run_id)
            targets = repo.targets(run_id)
        return {
            **_run_row(run),
            "input_uri": run.input_uri,
            "output_uri": run.output_uri,
            "targets": [
                {"ordinal": t.ordinal, "job_file_id": t.job_file_id, "source_uri": t.source_uri}
                for t in targets
            ],
            "events": [
                {
                    "status": e.status.value,
                    "attempt": e.attempt,
                    "component_version": e.component_version,
                    "error": e.error,
                    "occurred_at": e.occurred_at.isoformat() if e.occurred_at else None,
                }
                for e in events
            ],
        }

    @app.exception_handler(psycopg.Error)
    def _db_down(_request: Any, exc: Exception) -> JSONResponse:
        """5xx 로 답함 — 그래야 컨테이너가 재시도.

        여기서 200 을 주면 그 결과는 영원히 유실되고, 파일은 타임아웃까지 매달림.
        """
        return JSONResponse(
            status_code=503, content={"ok": False, "error": f"저장소에 못 씀: {exc}"}
        )

    return app


def _advance(repo: Any, config: OrchestratorSettings, settled: PipelineRun):
    """앞 run 이 성공함 — 다음 단계를 열거나 Job 을 닫음.

    **`deliver` 의 결과를 `job` 에 복사하지 않는다** — 그 run 의 `result_uri`
    가 곧 「팩이 어디로 갔나」의 답이고, 두 곳에 두면 재시도 한 번에 갈린다.
    """
    opened = external.open_next(repo, config, settled)
    if opened is None:
        #: 더 갈 데 없음 → **run 이 terminal 이 되는 네 경로 중 하나** (`OR-101`).
        #: 배리어가 「아직 남았다」로 `None` 을 준 경우에도 안전 — 그때는
        #: 열린 run 이 있으므로 `settle_job` 의 조건부 UPDATE 가 0행.
        repo.settle_job(settled.job_id)


def _progress(counts: dict[tuple[str, str], dict[str, int]]) -> list[dict]:
    """`PIPELINE` 표 × run 집계. 행이 없는 단계는 `PENDING` (`OR-206`).

    **Job 생성 직후에도 5개 항목이 나옴** — 「아직 안 왔다」와 「없다」는 다른 사건.
    """
    out: list[dict] = []
    for stage in PIPELINE:
        by_status = counts.get((stage.component_id, stage.run), {})
        total = sum(by_status.values())
        out.append(
            {
                "sequence_no": stage.sequence_no,
                "component_id": stage.component_id,
                "run": stage.run,
                "run_type": stage.run_type,
                "status": _stage_status(by_status, total),
                "total": total,
                "completed": by_status.get(RunStatus.COMPLETED.value, 0),
                "failed": by_status.get(RunStatus.FAILED.value, 0),
            }
        )
    return out


def _stage_status(by_status: dict[str, int], total: int) -> str:
    """단계 1줄의 표시 상태. run 이 없으면 `PENDING`."""
    if total == 0:
        return PENDING
    if by_status.get(RunStatus.FAILED.value, 0):
        return RunStatus.FAILED.value
    if by_status.get(RunStatus.COMPLETED.value, 0) == total:
        return RunStatus.COMPLETED.value
    return RunStatus.RUNNING.value


def _run_row(run: PipelineRun) -> dict:
    return {
        "run_id": run.run_id,
        "job_id": run.job_id,
        "sequence_no": run.sequence_no,
        "component_id": run.component_id,
        "run": run.run,
        "run_type": run.run_type,
        "ordinal": run.ordinal,
        "status": run.status.value,
        "attempt": run.attempt,
        "result_uri": run.result_uri,
        "component_version": run.component_version,
        "error": run.error,
    }


def _postgres_repo(dsn: str) -> RepoFactory:
    """기본 저장소 — 요청 1건에 연결 1개. 끝나면 닫음."""

    @contextmanager
    def open_repo() -> Iterator[Transitions]:
        with connect(dsn) as conn:
            yield Transitions(conn)

    return open_repo


def _refuse(code: int, reason: str) -> JSONResponse:
    return JSONResponse(status_code=code, content={"ok": False, "error": reason})


#: 모듈 수준 `app` 을 두지 않음 — 만들려면 import 시점에 `.env` 를 읽어야 하고,
#: 그러면 설정이 없는 환경에서 **import 만으로** 죽음.
#: 기동은 `python -m ardp.app.orchestrator serve` 담당.


__all__ = ["CallbackBody", "JobFileIn", "JobIn", "create_app"]
