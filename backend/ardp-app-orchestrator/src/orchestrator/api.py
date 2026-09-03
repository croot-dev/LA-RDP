"""오케스트레이터가 «듣는» 문 (:3071)

    POST /callback/{run_id}?t=…   OR-IF-001      POST /jobs                  OR-IF-003
    GET  /health                  OR-IF-002      POST /jobs/{job_id}/start   OR-IF-004
    GET  /jobs/{job_id}           OR-IF-005      GET  /runs/{run_id}         OR-IF-006

- `/execute` 는 열지 않음 — 오케스트레이터가 «보내는» 자리이지 받는 자리가 아님
- Dagster 와 다른 프로세스. 이 파일은 `dagster` 를 import 안 함 (`test_03`)
- 응답 코드가 컨테이너에게 지시 — 200: 끝(이미 끝난 run 도 200) · 404: 재시도 금지 ·
  422: 요청이 틀림 · 5xx: 재시도. **이미 끝난 run 에 4xx 를 주면 무한히 두드림**
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from orchestrator import identity, uri
from orchestrator.adapters.protocol import (
    CALLBACK_COMPLETED,
    CALLBACK_FAILED,
    CallbackResult,
)
from orchestrator.adapters.transitions import Transitions, connect
from orchestrator.settings import OrchestratorSettings
from orchestrator.stages import external
from orchestrator.stages.table import PIPELINE, first_stage
from orchestrator.state import Run, RunStatus
from orchestrator.uri import MalformedUri, from_http, under

COMPONENT = "ardp-app-orchestrator"

#: 요청 1건이 쓰는 저장소를 여는 자리.
#: **테스트가 «DB 없이» 규약을 확인하는 자리**이기도 함 —
#: 중복 콜백이 두 번 전이하지 않는지는 Postgres 없이도 검사 가능해야 함.
RepoFactory = Callable[[], Any]

#: 아직 run 이 하나도 없는 단계의 표시. 저장하지 않고 조회 때 만듦 (`OR-206`).
PENDING = "PENDING"

#: 커넥터 `ardp.scans.status` 의 「다 훑었다」. **남의 어휘라 여기 한 곳에만 적는다** —
#: 저쪽이 값을 바꾸면 고칠 자리가 하나여야 한다.
SCAN_DONE = "done"


class CallbackBody(BaseModel):
    """§2.2 의 콜백 본문.

        { "status": COMPLETED | FAILED, "status_msg": …,
          "output_uri": …, "component_version": … }

    - **모르는 필드는 통과** (`extra="allow"`). 필드를 더하는 일이 곧 다운타임이면 안 됨
    - `status_msg` 의 타입을 강제하지 않음 — 계약이 모양을 안 정했다
    """

    model_config = ConfigDict(extra="allow")

    status: str
    status_msg: Any = None
    output_uri: str | None = None
    component_version: str | None = None


class DestinationIn(BaseModel):
    """팩을 보낼 곳. **등록 요청 본문이 곧 원본이다.**

    목적지는 미리 등록해 두는 것이 아니라 Job 마다 정해진다. 그래서 커넥터의
    `connections` 에 없고, 여기 온 값을 `ardp.job_connection` 에 그대로 굳힌다.

    `config` 의 모양은 유형이 정한다 — **우리는 검증하지 않는다.** 유형별 스키마를
    아는 곳은 커넥터의 드라이버뿐이고, 여기서 흉내 내면 두 곳이 갈린다.
    """

    connection_type: str
    config: dict = Field(default_factory=dict)
    #: 비밀번호. `ardp.job_connection` 에만 들어가고 `job.parameters` 에는 안 담긴다 —
    #: 담으면 `GET /jobs` 응답과 로그로 그대로 나간다.
    secret: str | None = None


class JobIn(BaseModel):
    """`POST /jobs` 본문 (`OR-IF-003`).

    - 대상은 **`scan_ids` 로 받는다.** 선택의 정본이 커넥터의
      `scan_items.is_selected` 라, 화면이 그것을 내려받아 되올릴 이유가 없다.
      수만 줄짜리 요청 본문도 사라진다
    - `parameters` 는 컴포넌트의 `parameters` 로 **그대로** 넘어감 (§2.2).
      `domain_code` 같은 «남의» 어휘가 여기 담긴다
    """

    job_name: str
    scan_ids: list[int] = Field(min_length=1)
    destination: DestinationIn
    parameters: dict = Field(default_factory=dict)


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
        #: **토큰은 저장돼 있지 않다 — 지금 다시 계산해 비교한다** (identity.py).
        #: `run_id` 는 재료만 알면 계산 가능하므로 비밀값이 그 자리를 지킨다.
        #: 「없다」와 「틀렸다」를 구분해 주지 않음 — 구분하면 존재 여부가 샌다.
        #: `compare_digest` 인 이유는 앞자리부터 맞혀 보는 것을 막기 위함.
        expected = identity.callback_token(run_id, config.callback_secret)
        if not secrets.compare_digest(expected, t):
            return _refuse(404, "모르는 run")

        result = CallbackResult.from_payload(body.model_dump())
        if result.status not in (CALLBACK_COMPLETED, CALLBACK_FAILED):
            #: 계약의 어휘는 둘이다. 다른 값은 재시도해도 같으므로 4xx.
            return _refuse(422, f"status 는 COMPLETED|FAILED 다: {result.status!r}")

        with open_repo() as repo:
            run = repo.run(run_id)
            if run is None:
                return _refuse(404, "모르는 run")

            result_uri = result.output_uri
            if result_uri:
                try:
                    #: 컨테이너는 HTTP 주소로 답함. 접어서 `s3://` 로 저장하고,
                    #: 접는 김에 **우리가 준 자리 밑인지** 확인. 프리픽스는
                    #: 저장돼 있지 않다 — `run_id` 로 다시 계산한다 (규칙 ②).
                    result_uri = from_http(result_uri, config.s3_filer_url)
                except MalformedUri as exc:
                    return _refuse(422, str(exc))
                prefix = uri.run_prefix(config.s3_bucket, run.job_id, run.component_id, run.run_id)
                if not under(prefix, result_uri):
                    return _refuse(422, f"우리가 준 자리 밖: {result_uri} (자리: {prefix})")
            elif result.completed:
                return _refuse(422, "COMPLETED 인데 output_uri 없음 — 산출물 위치를 못 적음")

            outcome, settled = repo.settle(
                run_id,
                completed=result.completed,
                output_uri=result_uri,
                status_msg=result.status_msg,
                component_version=result.component_version,
                max_attempt=config.max_attempt_count,
            )

            #: **다음 단계 run 을 «같은 트랜잭션»에서 생성.**
            #: 나뉘면 앞 run 은 끝났는데 다음 run 이 없는 자리가 생기고,
            #: 그 대상은 조용히 멈춤 — 아무도 모르는 실패.
            if outcome == "completed" and settled is not None:
                _advance(repo, config, settled)
            elif outcome == "failed" and settled is not None:
                #: 한계 안이면 새 시도 행이 «열려» 있으므로 조건부 UPDATE 가 0행.
                #: `FAILED` 로 확정된 경우에만 실제로 닫힌다.
                repo.settle_job(settled.job_id)
            repo.commit()

        #: `already` 도 200 — 위 모듈 주석 참고.
        return {"ok": True, "outcome": outcome}

    # ── Job (`OR-IF-003` ~ `OR-IF-006`) ──────────────────────────────

    @app.post("/jobs", status_code=201, tags=["job"])
    def create_job(body: JobIn) -> Any:
        """Job 을 `DRAFT` 로 만들고 1단계 run 을 `REGISTERED` 로 등록.

        **그 run 들이 곧 대상 목록이다** — 별도 원장 테이블이 없다 (schema 참고).
        `REGISTERED` 는 대기열이 아니라서 저장만 하고 닫은 Job 이 밤사이 돌지 않는다.

        접속 정보는 이때 `ardp.job_connection` 에 **사본으로 굳는다.** 사용자가
        나중에 커넥션을 고치거나 지워도 이 Job 은 등록할 때 고른 그 정보로 끝까지 돈다.
        """
        stage = first_stage()
        with open_repo() as repo:
            module = repo.module(stage.component_nm, stage.module_nm)
            if module is None:
                return _refuse(
                    503,
                    f"카탈로그에 {stage.component_nm}/{stage.module_nm} 이 없다 — "
                    "migrate 가 안 돌았다",
                )
            refused = _check_scans(repo, body.scan_ids)
            if refused is not None:
                return refused

            #: **순서가 규칙이다.** 사본을 먼저 굳히고 그 사본을 조인해 run 을 만든다.
            #: 뒤집으면 run 이 가리킬 `job_connection_id` 가 아직 없다.
            job_id = repo.create_job(title=body.job_name, parameters=body.parameters)
            repo.snapshot_sources(job_id, body.scan_ids)
            repo.snapshot_destination(
                job_id,
                connection_nm=_destination_nm(body.destination),
                connection_type=body.destination.connection_type,
                config=body.destination.config,
                secret=body.destination.secret,
            )
            made = repo.register_targets(
                job_id=job_id,
                module_id=module.module_id,
                run_type=stage.run_type,
                scan_ids=body.scan_ids,
                namespace=str(identity.NAMESPACE),
            )
            #: **한 트랜잭션이다.** 나뉘면 사본은 있는데 대상이 없는 Job 이 남고,
            #: 사용자는 시작을 누를 수 있다.
            repo.commit()
        #: `file_count` 는 우리가 방금 등록한 대상 수다 — 컬럼을 읽은 값이 아니다.
        return {"job_id": job_id, "status": "DRAFT", "file_count": made}

    @app.post("/jobs/{job_id}/start", tags=["job"])
    def start_job(job_id: int) -> Any:
        """`DRAFT` → `RUNNING`. `REGISTERED → REQUESTED` 는 `activate_jobs` 센서가 함.

        여기서 옮기지 않는 이유 — 화면 요청 1건이 10만 행 UPDATE 를
        기다리게 됨. 상태만 옮기고 나머지는 센서가 집어감.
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
        stage = first_stage()
        last = PIPELINE[-1]
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            counts = repo.stage_counts(job_id)
            #: **컬럼이 아니라 질의 결과** — deliver run 의 output_uri 다.
            deliver = repo.module(last.component_nm, last.module_nm)
            delivered = (
                repo.stage_output(job_id, deliver.module_id) if deliver is not None else None
            )
        return {
            "job_id": job.job_id,
            "title": job.title,
            "status": job.status.value,
            #: 파일 수 = 1단계 run 의 수. 세면 나오는 값이라 저장하지 않는다.
            "file_count": sum(counts.get((stage.component_nm, stage.module_nm), {}).values()),
            "parameters": job.parameters,
            "delivered_uri": delivered,
            "status_msg": job.status_msg,
            "pipeline": _progress(counts),
        }

    @app.get("/jobs/{job_id}/runs", tags=["job"])
    def read_job_runs(
        job_id: int, component_nm: str | None = None, status: str | None = None
    ) -> Any:
        with open_repo() as repo:
            job = repo.job(job_id)
            if job is None:
                return _refuse(404, "모르는 job")
            runs = repo.runs_of_job(job_id, component_nm=component_nm, status=status)
        return {"job_id": job_id, "runs": [_run_row(r) for r in runs]}

    @app.get("/runs/{run_id}", tags=["job"])
    def read_run(run_id: str) -> Any:
        """run 1건 + 시도 이력. **행이 곧 계보다** — 별도 이벤트 테이블이 없다."""
        with open_repo() as repo:
            run = repo.run(run_id)
            if run is None:
                return _refuse(404, "모르는 run")
            attempts = repo.attempts(run_id)
        return {
            **_run_row(run),
            "input_uri": run.input_uri,
            "attempts": [
                {
                    "attempt_seq": a.attempt_seq,
                    "status": a.status.value,
                    "status_msg": a.status_msg,
                    "output_uri": a.output_uri,
                    "requested_at": a.requested_at.isoformat() if a.requested_at else None,
                    "completed_at": a.completed_at.isoformat() if a.completed_at else None,
                }
                for a in attempts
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


def _advance(repo: Any, config: OrchestratorSettings, settled: Run) -> None:
    """앞 run 이 성공함 — 다음 단계를 열거나 Job 을 닫음.

    **`deliver` 의 결과를 `job` 에 복사하지 않는다** — 그 run 의 `output_uri`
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
        by_status = counts.get((stage.component_nm, stage.module_nm), {})
        total = sum(by_status.values())
        out.append(
            {
                "sequence_no": stage.sequence_no,
                "component_nm": stage.component_nm,
                "module_nm": stage.module_nm,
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
    if by_status.get(RunStatus.REGISTERED.value, 0) == total:
        return RunStatus.REGISTERED.value
    return RunStatus.RUNNING.value


def _run_row(run: Run) -> dict:
    return {
        "run_id": run.run_id,
        "job_id": run.job_id,
        "component_id": run.component_id,
        "component_nm": run.component_nm,
        "module_nm": run.module_nm,
        "run_type": run.run_type,
        "status": run.status.value,
        "attempt_seq": run.attempt_seq,
        "output_uri": run.output_uri,
        "status_msg": run.status_msg,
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


def _check_scans(repo: Any, scan_ids: list[int]) -> JSONResponse | None:
    """등록 «전»에 거절할 것. 통과하면 `None`.

    **여기서 안 거르면 사용자가 이유를 두 번 찾는다.** 저장은 됐는데 시작을 눌러도
    아무 일이 안 일어나고, 사유는 `job.status_msg` 에만 남는다.
    """
    found = {s.scan_id: s for s in repo.scans_for_registration(scan_ids)}
    missing = [i for i in scan_ids if i not in found]
    if missing:
        return _refuse(404, f"모르는 스캔: {missing}")

    unfinished = sorted(s.scan_id for s in found.values() if s.status != SCAN_DONE)
    if unfinished:
        #: 진행 중인 스캔의 목록은 아직 확정이 아니다. 지금 펼치면 그 뒤에 찾은
        #: 파일이 이 Job 에 안 들어가고, 아무도 그것을 모른다.
        return _refuse(400, f"아직 끝나지 않은 스캔: {unfinished}")

    if not sum(s.selected_count for s in found.values()):
        return _refuse(400, "선택된 항목이 0건 — 대상 없는 Job 은 만들지 않는다")
    return None


def _destination_nm(destination: DestinationIn) -> str:
    """목적지의 표시용 이름. 등록해 둔 것이 아니라 요청으로 오므로 이름이 없다.

    **조회에 안 쓴다** — 목적지는 Job 당 하나라 `role` 로 찾는다. 화면과 로그에서
    「어디로 보냈나」를 사람이 읽게 하는 값이고, 그래서 못 만들면 유형으로 접는다.
    """
    host = destination.config.get("host")
    port = destination.config.get("port")
    return f"{host}:{port}" if host and port else destination.connection_type


#: 모듈 수준 `app` 을 두지 않음 — 만들려면 import 시점에 `.env` 를 읽어야 하고,
#: 그러면 설정이 없는 환경에서 **import 만으로** 죽음.
#: 기동은 `python -m orchestrator serve` 담당.


__all__ = ["CallbackBody", "DestinationIn", "JobIn", "create_app"]
