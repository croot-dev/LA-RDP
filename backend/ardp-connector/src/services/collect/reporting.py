"""수집 결과를 오케스트레이터에 콜백으로 보고한다.

2xx 를 받은 run 만 보고 완료로 기록한다. 콜백 본문 규격은 루트 `contracts/interface.md` 의 `작업
등록 및 콜백` 절에 있다.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

import httpx

from src.domain import RunReport
from src.enums import ItemStatus
from src.repositories.collect_runs import CollectRunRepository

#: 워커와 같은 로거 이름을 쓴다. 운영 로그에서 쓰던 식별자를 유지하기 위해서다.
_log = logging.getLogger("connector.collect")

#: 콜백 `status` 값이다. 계약이 정한 두 값만 쓴다.
CALLBACK_COMPLETED = "COMPLETED"
CALLBACK_FAILED = "FAILED"


def _new_http_client() -> httpx.AsyncClient:
    """콜백 전송용 HTTP 클라이언트를 만든다. 테스트는 이 함수를 `MockTransport` 로 바꾼다."""
    return httpx.AsyncClient(timeout=10.0)


def callback_payload(report: RunReport, component_version: str) -> dict[str, object]:
    """run 1건의 콜백 본문을 만든다.

    성공이면 `status_msg` 에 LINEAGE_INFO, 실패면 오류 코드를 넣는다. LINEAGE_INFO 최상위
    `size_bytes` 는 계약에 없지만 오케스트레이터 `size_of()` 가 읽으므로 유지한다.
    """
    if report.state is ItemStatus.SUCCEEDED:
        outputs = report.outputs or _one_output(report)
        primary = next((o for o in outputs if o.get("role") == "primary"), outputs[0])
        info: dict[str, object] = {
            "outputs": outputs,
            "inputs": [{"uri": report.source_path}],
            "steps": [
                {
                    "name": "collect",
                    "tool": f"ardp-connector/{component_version}",
                    "started_at": _moment(report.started_at),
                    "ended_at": _moment(report.finished_at),
                    "inputs": [report.source_path],
                    "outputs": [o["name"] for o in outputs],
                }
            ],
            "source_hash": report.source_hash,
            "size_bytes": report.size_bytes,
        }
        if report.extra:
            info.update(report.extra)
        return {
            "status": CALLBACK_COMPLETED,
            "status_msg": json.dumps(info, ensure_ascii=False),
            "output_uri": primary["uri"],
            "component_version": component_version,
        }
    return {
        "status": CALLBACK_FAILED,
        "status_msg": json.dumps({"error_code": report.error_code, "error": report.error}),
        "output_uri": None,
        "component_version": component_version,
    }


def _one_output(report: RunReport) -> list[dict[str, object]]:
    """`outputs` 컬럼이 없던 마이그레이션 008 이전 run 의 산출물 목록을 만든다.

    `output_uri` · `size_bytes` · `source_hash` 컬럼 값으로 `primary` 산출물 1개를 구성한다.
    """
    uri = report.output_uri or ""
    return [
        {
            "uri": uri,
            "name": uri.rsplit("/", 1)[-1],
            "bytes": report.size_bytes,
            "sha256": report.source_hash,
            "role": "primary",
        }
    ]


def _moment(value: datetime | None) -> str | None:
    """시각을 ISO 8601 문자열로 바꾼다. 값이 없으면 JSON `null` 이 되도록 `None` 을 반환한다."""
    return value.isoformat() if value is not None else None


async def send_reports(
    reports: list[RunReport],
    current_version: str,
    *,
    repository: CollectRunRepository,
    stopping: asyncio.Event,
) -> int:
    """종료된 run 을 각 `callback_url` 로 보내고 `mark_reported` 까지 성공한 건수를 반환한다.

    2xx 가 아니거나 예외가 나면 그 run 은 다음 주기에 다시 보낸다. 오케스트레이터는 이미 끝난 run 의
    콜백에도 200 을 반환하므로 다시 보내도 안전하다.
    """
    sent = 0
    async with _new_http_client() as client:
        for report in reports:
            if stopping.is_set():
                break
            # 잘못된 URL 은 `httpx.HTTPError` 가 아니라 `InvalidURL`·`ValueError` 를 내므로 모든
            # 예외를 잡는다. 한 run 의 실패로 같은 배치의 나머지 run 을 건너뛰지 않기 위해서다.
            try:
                payload = callback_payload(report, current_version)
                response = await client.post(report.callback_url, json=payload)
                if not response.is_success:
                    _log.warning(
                        "콜백이 실패 응답을 반환했다. 다음 주기에 다시 보낸다: run_id=%s status=%d",
                        report.run_id,
                        response.status_code,
                    )
                    continue
                await repository.mark_reported(report.run_id)
                sent += 1
            except Exception:  # noqa: BLE001 (한 건의 실패로 나머지가 막히면 안 된다)
                _log.exception(
                    "run %s 의 보고가 실패했다. 다음 주기에 다시 시도한다", report.run_id
                )
    return sent
