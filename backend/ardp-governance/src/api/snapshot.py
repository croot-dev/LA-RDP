"""판 스냅샷 실행 — 다른 컴포넌트와 같은 표면 (interface.md §2.2).

    POST /v1/policy_snapshot/execute   202 → gov.json 을 output_uri 밑에 쓰고 callback_url 로 알린다

202 는 「받았다」다. 쓰기와 콜백은 응답 뒤에 한다. 오케스트레이터는 Job 마다 한 번 부르고,
콜백이 온 뒤에야 의미 분석을 보낸다.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import httpx
from fastapi import APIRouter, BackgroundTasks, Request, status
from pydantic import BaseModel, Field

from ..settings import GovernanceSettings
from ..snapshot import SnapshotRefused, take
from ..storage import S3Storage, Storage
from .health import COMPONENT, RUNS, component_version

router = APIRouter(tags=["pipeline"])

#: 이 라우트가 여는 모듈. `/health` 의 `runs` 가 정본이다.
MODULE = "policy_snapshot"
assert MODULE in RUNS
#: 콜백 전송 시도 횟수. 연결 오류와 5xx 만 다시 시도한다 (component-surface.md §4).
CALLBACK_ATTEMPTS = 3
log = logging.getLogger(COMPONENT)
_sleep = time.sleep


class ExecuteIn(BaseModel):
    """공통 본문 4필드 (interface.md §2.2)."""

    input_uri: str = Field(description="Job 프리픽스. 읽지 않는다 — run 의 신원 재료일 뿐이다")
    output_uri: str = Field(description="run 프리픽스. 슬래시로 끝난다. gov.json 이 여기 놓인다")
    callback_url: str
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="`policy_version` 이 있으면 그 판, 없으면 지금의 ACTIVE 기준을 봉인한 판",
    )


class AcceptedOut(BaseModel):
    accepted: bool = True
    component_version: str


@router.post(
    f"/v1/{MODULE}/execute",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AcceptedOut,
    summary="판 스냅샷(gov.json) 쓰기",
)
def execute(body: ExecuteIn, request: Request, tasks: BackgroundTasks) -> AcceptedOut:
    """봉인된 판 하나를 `output_uri` 밑 `gov.json` 으로 쓰고 결과를 콜백으로 보냅니다."""
    tasks.add_task(_run, request.app.state.pool, _storage(request), body)
    return AcceptedOut(component_version=component_version())


def _storage(request: Request) -> Storage | None:
    """테스트는 `app.state.storage` 로 갈아 끼운다. 설정이 비면 `None` — 콜백에서 실패를 알린다."""
    injected = getattr(request.app.state, "storage", None)
    if injected is not None:
        return injected
    try:
        return S3Storage(GovernanceSettings())
    except ValueError as exc:
        log.error("스냅샷 저장소를 열 수 없다: %s", exc)
        return None


def _run(pool: Any, storage: Storage | None, body: ExecuteIn) -> None:
    if storage is None:
        _callback(body.callback_url, _failed("storage_unconfigured", "ARDP_S3_* 가 비어 있다"))
        return
    version = body.parameters.get("policy_version") or None
    try:
        with pool.connection() as conn:
            snapshot, info = take(
                conn,
                storage,
                output_uri=body.output_uri,
                version=version,
                tool=f"{COMPONENT}/{component_version()}",
            )
    except SnapshotRefused as exc:
        _callback(body.callback_url, _failed(exc.error_code, str(exc)))
        return
    except Exception as exc:  # noqa: BLE001 — 무엇이든 콜백으로 알린다. 안 알리면 run 이 멈춘다
        log.exception("스냅샷 실패")
        _callback(body.callback_url, _failed("snapshot_failed", f"{type(exc).__name__}: {exc}"))
        return
    _callback(
        body.callback_url,
        {
            "status": "COMPLETED",
            "status_msg": json.dumps(info, ensure_ascii=False),
            "output_uri": snapshot.uri,
            "component_version": component_version(),
        },
    )


def _failed(error_code: str, message: str) -> dict[str, Any]:
    return {
        "status": "FAILED",
        "status_msg": json.dumps({"error_code": error_code, "error": message}, ensure_ascii=False),
        "output_uri": None,
        "component_version": component_version(),
    }


def _callback(url: str, body: dict[str, Any]) -> None:
    """결과를 콜백으로 보낸다. 연결 오류와 5xx 는 다시 시도하고 4xx 는 바로 멈춘다."""
    for attempt in range(1, CALLBACK_ATTEMPTS + 1):
        try:
            response = httpx.post(url, json=body, timeout=30)
        except httpx.InvalidURL as exc:
            log.error("콜백 주소가 잘못되었다 %s: %s", url, exc)
            return
        except httpx.HTTPError as exc:
            log.warning("콜백 연결 실패 %s (%d/%d): %s", url, attempt, CALLBACK_ATTEMPTS, exc)
        else:
            if response.status_code < 500:
                log.info("콜백 %s %s", response.status_code, url)
                return
            log.warning("콜백 %s (%d/%d) %s", response.status_code, attempt, CALLBACK_ATTEMPTS, url)
        if attempt < CALLBACK_ATTEMPTS:
            _sleep(2**attempt)
    log.error("콜백 전송을 포기했다 %s", url)
