"""패키저가 «듣는» 문 (:8104) — interface.md §2.2 의 컨테이너 쪽 표면.

    GET  /health               200 {status, component, component_version, runs}
    POST /bundling/execute     202 → 계보를 되짚어 팩을 봉인하고 callback_url 로 결과 POST
    POST /publishing/execute   202 → 팩의 포인터를 남기고 callback_url 로 결과 POST

- 요청 본문에 `job_id` · `run_id` 가 «없다» — 신원은 `output_uri` 의 모양
  (`s3://…/job/{job}/{component}/{run}/`) 에서 읽는다 (interface.md §1).
- 202 는 「받았다」다. 일은 응답 뒤에 하고, 결과는 콜백 한 번으로 알린다.
  콜백이 4xx 면 멈춘다 — 재시도하지 않는다 (오케스트레이터 규약).
- 봉인은 오케스트레이터의 계보 API(OR-IF-014)를 «읽어서» 한다. DB 를 보지 않는다 (규칙 1).
"""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
from fastapi import BackgroundTasks, FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .assemble import Target, assemble
from .settings import PackagerSettings
from .storage import S3Storage, Storage

VERSION = "0.1.0"
COMPONENT = "ardp-packager"
RUNS = ("bundling", "publishing")
log = logging.getLogger(COMPONENT)


class ExecuteIn(BaseModel):
    input_uri: str
    output_uri: str = Field(description="run 프리픽스. 슬래시로 끝난다")
    callback_url: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class HttpOrchestrator:
    """OR-IF-014 를 HTTP 로 읽는다. 쪽을 끝까지 넘긴다."""

    def __init__(self, base: str, client: httpx.Client) -> None:
        self._base, self._client = base.rstrip("/"), client

    def documents(self, job_id: int) -> list[dict[str, Any]]:
        #: 쪽 번호로 끝까지 넘긴다. **`total_pages` 로 끝을 판정한다** — 빈 쪽을 끝으로 보면
        #: 마지막 쪽이 정확히 `size` 로 떨어질 때 한 바퀴를 더 돈다. 2026-09-18 이전의
        #: `cursor` · `next_cursor` 키셋은 없어졌다 (OR-IF-014).
        out: list[dict[str, Any]] = []
        page = 1
        while True:
            r = self._client.get(
                f"{self._base}/jobs/{job_id}/lineage/documents",
                params={"page": page, "size": 200},
                timeout=30,
            )
            r.raise_for_status()
            body = r.json()
            out.extend(body["documents"])
            if page >= body["total_pages"]:
                return out
            page += 1

    def graph(self, job_id: int) -> dict[str, Any]:
        r = self._client.get(f"{self._base}/jobs/{job_id}/lineage/graph", timeout=30)
        r.raise_for_status()
        return r.json()


def create_app(
    settings: PackagerSettings | None = None, *, storage: Storage | None = None
) -> FastAPI:
    config = settings or PackagerSettings()
    store = storage or S3Storage(
        endpoint=config.s3_endpoint,
        access_key=config.s3_access_key,
        secret_key=config.s3_secret_key,
        region=config.s3_region,
    )
    app = FastAPI(title=COMPONENT, version=VERSION, summary="팩 봉인(bundling) · 발행(publishing)")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "component": COMPONENT,
            "component_version": VERSION,
            "runs": list(RUNS),
        }

    @app.post("/bundling/execute", status_code=202)
    def bundling(request: ExecuteIn, tasks: BackgroundTasks) -> JSONResponse:
        try:
            target = Target.of(request.output_uri)
        except ValueError as exc:
            return JSONResponse(status_code=422, content={"accepted": False, "error": str(exc)})
        tasks.add_task(_bundle, config, store, target, request)
        return JSONResponse(
            status_code=202, content={"accepted": True, "component_version": VERSION}
        )

    @app.post("/publishing/execute", status_code=202)
    def publishing(request: ExecuteIn, tasks: BackgroundTasks) -> JSONResponse:
        tasks.add_task(_publish, store, request)
        return JSONResponse(
            status_code=202, content={"accepted": True, "component_version": VERSION}
        )

    return app


# ── 일 — 응답 «뒤»에 돈다 ─────────────────────────────────────────────


def _bundle(config: PackagerSettings, store: Storage, target: Target, request: ExecuteIn) -> None:
    try:
        with httpx.Client() as client:
            pack = assemble(
                target, HttpOrchestrator(config.orchestrator_callback_url, client), store
            )
        for path, data in pack.files.items():
            store.put(target.prefix + path, data)
        log.info("봉인 %s → %s (%s)", pack.manifest.pack_id, target.prefix, pack.summary)
        _callback(
            request.callback_url,
            {
                "status": "COMPLETED",
                "status_msg": json.dumps(pack.summary, ensure_ascii=False),
                "output_uri": target.prefix + "manifest.json",
                "component_version": VERSION,
            },
        )
    except Exception as exc:  # noqa: BLE001 — 무엇이든 «실패»로 알린다. 조용히 죽지 않는다
        log.exception("봉인 실패 %s", target.prefix)
        _callback(
            request.callback_url,
            {
                "status": "FAILED",
                "status_msg": f"봉인 실패: {type(exc).__name__}: {exc}",
                "output_uri": None,
                "component_version": VERSION,
            },
        )


def _publish(store: Storage, request: ExecuteIn) -> None:
    """포인터만 남긴다. 팩을 복사하지 않는다 — digest 가 있으므로 가리키면 된다.

    목적지(FTP · DB) 전송은 아직 없다. 그 사실을 포인터에 적는다 — 「됐다」로 꾸미지 않는다.
    """
    try:
        manifest = json.loads(store.get(request.input_uri).decode("utf-8"))
        pointer = {
            "pack_uri": request.input_uri,
            "pack_id": manifest.get("pack_id"),
            "manifest_sha256": _sha(store.get(request.input_uri)),
            "destination_connection_id": request.parameters.get("destination_connection_id"),
            "delivered": False,
            "note": "목적지 전송은 아직 구현되지 않았다 — 포인터만 남긴다",
        }
        uri = request.output_uri + "published.json"
        store.put(uri, json.dumps(pointer, ensure_ascii=False, indent=2).encode("utf-8"))
        _callback(
            request.callback_url,
            {
                "status": "COMPLETED",
                "status_msg": json.dumps(pointer, ensure_ascii=False),
                "output_uri": uri,
                "component_version": VERSION,
            },
        )
    except Exception as exc:  # noqa: BLE001
        log.exception("발행 실패 %s", request.input_uri)
        _callback(
            request.callback_url,
            {
                "status": "FAILED",
                "status_msg": f"발행 실패: {type(exc).__name__}: {exc}",
                "output_uri": None,
                "component_version": VERSION,
            },
        )


def _callback(url: str, body: dict[str, Any]) -> None:
    try:
        r = httpx.post(url, json=body, timeout=30)
        log.info("콜백 %s %s", r.status_code, url)
    except httpx.HTTPError as exc:
        log.error("콜백 실패 %s: %s", url, exc)


def _sha(data: bytes) -> str:
    import hashlib

    return "sha256:" + hashlib.sha256(data).hexdigest()


def main() -> None:
    """`ardp-packager` 명령 — 포트는 `.env` 에서 (규칙 1)."""
    import uvicorn

    settings = PackagerSettings()
    logging.basicConfig(level=settings.log_level.upper())
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",
        port=settings.packager_port,
        log_level=settings.log_level.lower(),
    )  # noqa: S104


__all__ = ["COMPONENT", "VERSION", "HttpOrchestrator", "create_app", "main"]
