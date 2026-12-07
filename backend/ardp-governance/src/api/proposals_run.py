"""제안 가져오기 실행 라우트(`GV-IF-002`). 다른 컴포넌트와 같은 실행 표면(interface.md §2.2).

    POST /v1/proposal_import/execute   202 → 문서마다 candidates.json 을 후보로 등록하고 콜백

오케스트레이터가 Job 마다 한 번, 의미 분석이 모두 끝난 뒤 호출. 읽는 범위는 자기 run
폴더뿐. 의미 분석이 남긴 묶음은 오케스트레이터가 전송 전에
`{output_uri}candidates/{document_id}.json` 으로 복사하고 `parameters.documents[].uri` 로
전달. 제안이 없는 문서는 목록에서 빠짐.

묶음마다 `apply` 를 따로 실행. 묶음 하나가 거부되어도 다른 문서의 후보는 등록하기 위함.
하나라도 거부되면 `FAILED` 로 콜백. `status_msg` 는 JSON 이며 `created` 는 새로 만든 후보
수. 오케스트레이터는 이 값이 0 이 아니거나 `FAILED` 이면 관계 분석을 검수 대기로 엶.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Request, status
from pydantic import BaseModel, Field, ValidationError

from ..proposal_import import apply
from ..proposals import ProposalBatch
from ..storage import Storage
from .health import COMPONENT, RUNS, component_version
from .snapshot import AcceptedOut, _callback, _failed, _storage

router = APIRouter(tags=["pipeline"])

#: 이 라우트의 모듈 이름. `health.RUNS` 에 있어야 함(import 시 assert).
MODULE = "proposal_import"
assert MODULE in RUNS
#: `output_uri` 밑에 남기는 문서별 결과 파일. 보낸 쪽에 돌려줄 용도.
REPORT = "proposal_report.json"
log = logging.getLogger(COMPONENT)


class ExecuteIn(BaseModel):
    """공통 본문 4필드 (interface.md §2.2)."""

    input_uri: str = Field(
        description="의미 분석 컴포넌트 프리픽스. 읽지 않는다 — run 의 신원 재료"
    )
    output_uri: str = Field(description="run 프리픽스. 슬래시로 끝난다. 결과 보고서가 여기 놓인다")
    callback_url: str
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="`documents` — [{document_id, uri}]. uri 는 output_uri 밑에 놓인 묶음 사본",
    )


@router.post(
    f"/v1/{MODULE}/execute",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AcceptedOut,
    summary="제안 가져오기 — candidates.json 을 후보로 등록",
)
def execute(body: ExecuteIn, request: Request, tasks: BackgroundTasks) -> AcceptedOut:
    """문서마다 `candidates.json` 을 후보로 등록하고 결과를 콜백으로 보냅니다."""
    tasks.add_task(_run, request.app.state.pool, _storage(request), body)
    return AcceptedOut(component_version=component_version())


def _run(pool: Any, storage: Storage | None, body: ExecuteIn) -> None:
    """백그라운드 실행. 보고서 기록 후 콜백. 예외는 모두 실패 콜백으로 알림."""
    if storage is None:
        _callback(body.callback_url, _failed("storage_unconfigured", "ARDP_S3_* 가 비어 있다"))
        return
    try:
        documents, totals = _import(
            pool, storage, body.parameters.get("documents") or [], own=body.output_uri
        )
        report = {"format": "ardp.governance.proposal-report/1", **totals, "documents": documents}
        written = body.output_uri + REPORT
        storage.put(
            written,
            json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"),
            "application/json",
        )
    except Exception as exc:  # noqa: BLE001 — 무엇이든 콜백으로 알린다. 안 알리면 run 이 멈춘다
        log.exception("제안 가져오기 실패")
        _callback(body.callback_url, _failed("import_failed", f"{type(exc).__name__}: {exc}"))
        return
    failed = totals["rejected"] > 0
    message = dict(totals)
    if failed:
        message |= {"error_code": "proposals_rejected", "error": "거부된 묶음이 있다 — 보고서 참고"}
    _callback(
        body.callback_url,
        {
            "status": "FAILED" if failed else "COMPLETED",
            "status_msg": json.dumps(message, ensure_ascii=False),
            "output_uri": written,
            "component_version": component_version(),
        },
    )


def _import(
    pool: Any, storage: Storage, documents: list[dict[str, Any]], *, own: str
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """문서마다 묶음을 읽어 등록. 문서별 결과와 합계 반환.

    합계: `documents` · `created` · `skipped`(이미 있음) · `rejected`(받지 못한 묶음).
    자기 run 폴더(`own`) 밖의 `uri` 는 읽지 않고 거부.
    """
    totals = {"documents": len(documents), "created": 0, "skipped": 0, "rejected": 0}
    results: list[dict[str, Any]] = []
    for doc in documents:
        source = str(doc.get("uri") or "")
        entry: dict[str, Any] = {"document_id": doc.get("document_id"), "uri": source}
        results.append(entry)
        if not source.startswith(own):
            entry |= {"result": "rejected", "reason": "자기 run 폴더 밖이다 — 읽지 않는다"}
            totals["rejected"] += 1
            continue
        data = storage.get(source)
        if data is None:
            entry |= {"result": "rejected", "reason": "놓였다던 묶음이 없다"}
            totals["rejected"] += 1
            continue
        try:
            batch = ProposalBatch.model_validate_json(data)
        except ValidationError as exc:
            entry |= {"result": "rejected", "reason": f"형식이 맞지 않다 — {exc.error_count()}건"}
            totals["rejected"] += 1
            continue
        with pool.connection() as conn:
            report = apply(conn, batch, actor=f"agent:{batch.proposed_by}", dry_run=False)
        counts = report.counts()
        entry |= {
            "result": "applied" if report.applied else "rejected",
            "batch_id": report.batch_id,
            "counts": counts,
            "warnings": report.warnings,
            "rejected": [
                {"kind": o.kind, "label": o.label, "reason": o.reason} for o in report.rejected
            ],
        }
        if not report.applied:
            totals["rejected"] += 1
            continue
        totals["created"] += sum(row["created"] for row in counts.values())
        totals["skipped"] += sum(row["skipped"] for row in counts.values())
    return results, totals
