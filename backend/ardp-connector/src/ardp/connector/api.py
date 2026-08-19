"""DataConnector 컴포넌트 API — **인바운드 어댑터.**

헥사곤의 바깥이다. 여기 있는 것은 HTTP 를 `DataConnectorService` 호출로 옮기는
일뿐이고, 규칙은 하나도 없다. 규칙이 여기 생기면 파이프라인이 부를 때와
화면이 부를 때가 갈린다.

프론트는 이 포트를 직접 부르지 않는다 — `ardp-app-api`가 중계한다.
`ardp-app-api` 를 거치는 이유는 인증·관측·에러 형식이 한 곳에서 정해지기 때문이다 (ADR 0004).

── 경로가 표의 것과 같은 이유 ──────────────────────────────────────
`/data-connector/*` 는 인터페이스 정의서(DC-API-001~008)의 URI 그대로다.
`ardp-app-api` 가 `/api/v1` 아래에 그대로 얹으므로, 표 한 줄이 곧 `ardp-app-api` 의 한 줄이 된다.
중간에서 이름을 바꾸면 그 표는 두 번 읽어야 하는 문서가 된다.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ardp.connector.domain import ConnectionKind, SpecOptions
from ardp.connector.service import ConnectorError, DataConnectorService, NotFound
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

PREFIX = "/data-connector"


# ── 요청 ─────────────────────────────────────────────────────────────
class ConnectionRequest(BaseModel):
    name: str
    root_path: str
    kind: ConnectionKind = ConnectionKind.FILESYSTEM


class SpecRequest(BaseModel):
    name: str
    connection_id: str
    include_archives: bool = False


class ScanRequest(BaseModel):
    spec_id: str


class FileQuery(BaseModel):
    """**POST 로 조회하는 이유**: 검색어·페이지가 본문에 들어간다.

    경로가 길어지면 프록시마다 상한이 달라 «검색어가 길 때만» 실패한다.
    표(DC-API-007)가 POST 로 적힌 것도 같은 이유로 읽는다.
    """

    spec_id: str
    query: str = ""
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=50, ge=1, le=500)


class FileFlagRequest(BaseModel):
    spec_id: str
    file_ids: list[str]
    value: bool = True


class ApplyRequest(BaseModel):
    spec_id: str


class CollectRequest(BaseModel):
    """DC-F101 — **파일 하나**의 수집 요청. Data Handler 가 부른다."""

    spec_id: str
    file_id: str


# ── 응답 ─────────────────────────────────────────────────────────────
class FileView(BaseModel):
    id: str
    path: str
    name: str
    ext: str
    size_bytes: int
    modified_at: str
    selected: bool
    excluded: bool
    collect_state: str
    object_key: str = ""
    source_hash: str = ""


class FilePage(BaseModel):
    """화면이 «총 237개 · 12페이지»를 그리려면 둘 다 필요하다."""

    files: list[FileView]
    total: int


def create_app(
    service: DataConnectorService,
    step_runner: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> FastAPI:
    """서비스를 **주입받는다.** 여기서 조립하지 않는다 — 조립은 `__main__` 의 일이다.

    ── `Depends` 를 쓰지 않는 이유 ────────────────────────────────
    서비스는 프로세스에 하나뿐인 싱글턴이다. FastAPI 의 의존성 주입은 «요청마다
    달라지는 것»을 위한 장치이고, 싱글턴에 쓰면 얻는 것 없이 해석 규칙만 늘어난다.
    실제로 한 번 물렸다 — 의존성 별칭을 함수 «안»에 두면 `from __future__ import
    annotations` 아래에서 FastAPI 가 그 이름을 찾지 못한다. 클로저가 더 정직하다.
    """
    app = FastAPI(
        title="ARDP DataConnector",
        version="1",
        description="원천과의 연결 · 스캔 · 선택 · 수집. 프론트는 `ardp-app-api` 를 통해 부른다.",
    )

    # ── 연결 (DC-F301) ─────────────────────────────────────────────
    @app.post(f"{PREFIX}/connections", tags=["connections"], status_code=201)
    def register_connection(payload: ConnectionRequest) -> dict[str, Any]:
        return _dump(service.register_connection(payload.name, payload.root_path, payload.kind))

    @app.get(f"{PREFIX}/connections", tags=["connections"])
    def list_connections() -> list[dict[str, Any]]:
        """표에 없지만 화면이 요구한다 — Job 생성의 Connection 목록."""
        return [_dump(c) for c in service.list_connections()]

    @app.post(f"{PREFIX}/connections/{{connection_id}}/test", tags=["connections"])
    def test_connection(connection_id: str) -> dict[str, Any]:
        """등록 모달의 «연결 테스트» 버튼. 표에 없지만 화면에 있다."""
        check = service.check_connection(connection_id)
        return {"ok": check.ok, "message": check.message}

    # ── 정의 (DC-F302) ─────────────────────────────────────────────
    @app.post(f"{PREFIX}/specs", tags=["specs"], status_code=201)
    def create_spec(payload: SpecRequest) -> dict[str, Any]:
        return _dump(
            service.create_spec(
                payload.name,
                payload.connection_id,
                SpecOptions(include_archives=payload.include_archives),
            )
        )

    @app.get(f"{PREFIX}/specs", tags=["specs"])
    def list_specs(state: str = "") -> list[dict[str, Any]]:
        """정의 목록. `state=applied` 면 **확정된 것만**.

        묻는 곳이 둘이다 — 화면(Job 목록)과 오케스트레이터(원천 발견 센서).
        센서에게 「무엇이 수집 대상인가」는 곧 «확정된 spec» 이다.
        """
        return [_dump(s) for s in svc_list_specs(service, state)]

    # ── 스캔 (DC-F303) ─────────────────────────────────────────────
    @app.post(f"{PREFIX}/scan", tags=["scan"], status_code=202)
    def start_scan(payload: ScanRequest, background: BackgroundTasks) -> dict[str, Any]:
        """**접수하고 즉시 돌려준다.** 훑기는 뒤에서 돈다.

        동기로 처리하면 파일이 많은 원천에서 요청이 타임아웃으로 끊기고,
        화면은 스캔이 «실패»한 것으로 읽는다 — 실제로는 돌고 있는데.
        """
        scan = service.start_scan(payload.spec_id)
        background.add_task(service.run_scan, scan.id)
        return _dump(scan)

    @app.get(f"{PREFIX}/scan/{{scan_id}}", tags=["scan"])
    def get_scan(scan_id: str) -> dict[str, Any]:
        """화면의 «파일을 스캔하고 있습니다» 가 이것을 폴링한다."""
        return _dump(service.get_scan(scan_id))

    @app.post(f"{PREFIX}/scan/{{scan_id}}/cancel", tags=["scan"])
    def cancel_scan(scan_id: str) -> dict[str, Any]:
        return _dump(service.cancel_scan(scan_id))

    # ── 목록과 선택 (DC-F305 · DC-F306) ────────────────────────────
    @app.post(f"{PREFIX}/spec-files", tags=["files"], response_model=FilePage)
    def list_files(payload: FileQuery) -> FilePage:
        files, total = service.list_files(
            payload.spec_id, query=payload.query, offset=payload.offset, limit=payload.limit
        )
        return FilePage(files=[_file_view(f) for f in files], total=total)

    @app.post(f"{PREFIX}/spec-files/select", tags=["files"])
    def select_files(payload: FileFlagRequest) -> dict[str, int]:
        """표에 없지만 화면의 체크박스가 이것을 부른다."""
        changed = service.set_selected(payload.spec_id, payload.file_ids, selected=payload.value)
        return {"changed": changed}

    @app.post(f"{PREFIX}/spec-files/exclude", tags=["files"])
    def exclude_files(payload: FileFlagRequest) -> dict[str, int]:
        changed = service.set_excluded(payload.spec_id, payload.file_ids, excluded=payload.value)
        return {"changed": changed}

    # ── 확정 (DC-F304) ─────────────────────────────────────────────
    @app.post(f"{PREFIX}/apply", tags=["specs"])
    def apply(payload: ApplyRequest) -> dict[str, Any]:
        return _dump(service.apply(payload.spec_id))

    # ── 수집 (DC-F101) ─────────────────────────────────────────────
    @app.post(f"{PREFIX}/collect", tags=["collect"])
    def collect(payload: CollectRequest) -> FileView:
        """파일 하나. **동기다** — 부르는 쪽(Data Handler)이 재시도를 소유한다.

        여기서 뒤로 넘기면 실패가 «요청의 결과»가 아니게 되고, 오케스트레이터의
        retry_policy 가 걸 자리가 없어진다.
        """
        return _file_view(service.collect_file(payload.spec_id, payload.file_id))

    # ── 파이프라인 단계 ────────────────────────────────────────────
    @app.post(f"{PREFIX}/step", tags=["pipeline"])
    def run_step(request: dict[str, Any]) -> dict[str, Any]:
        """오케스트레이터의 디스패처가 «담당 단계»를 보낸다.

        본문은 `StepRequest`, 응답은 `StepManifest` — **계약 그대로**다. 여기서
        모양을 바꾸면 나가는 것과 들어오는 것이 다른 코드에서 나오게 되고,
        그 어긋남은 파드를 나누는 순간에만 드러난다.

        `dict` 를 그대로 받는 이유: 계약은 `ardp.core.contract` 가 소유한다.
        pydantic 모델로 다시 적으면 계약이 두 곳에 생기고 «둘 중 어느 쪽이
        진짜인가»를 실행해 봐야 알게 된다.
        """
        if step_runner is None:
            raise ConnectorError(
                "단계 실행이 조립되지 않았다 — 오브젝트 스토리지가 연결되지 않았다"
            )
        return step_runner(request)

    # ── 상태 ───────────────────────────────────────────────────────
    @app.get("/health", tags=["system"], include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok", "component": "data-connector"}

    # ── 오류를 «계약»으로 옮긴다 ───────────────────────────────────
    # `ardp-app-api` 는 이 상태 코드를 그대로 전달한다. 여기서 500 으로 새면 화면은
    # 「고객 입력이 틀렸다」와 「우리가 깨졌다」를 구분하지 못한다.
    #
    # 핸들러는 응답을 «돌려준다». 여기서 HTTPException 을 던지면 그것을 받아 줄
    # 곳이 없어 500 이 되고, 정확히 막으려던 증상이 나온다.
    @app.exception_handler(NotFound)
    def _not_found(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ConnectorError)
    def _bad_request(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    return app


def svc_list_specs(service: DataConnectorService, state: str):
    """`state` 를 열거형으로 «해석»하지 않는다 — 서비스가 아는 말로 넘긴다."""
    return service.list_specs(applied_only=state == "applied")


def _file_view(row) -> FileView:
    return FileView(
        id=row.id,
        path=row.file.path,
        name=row.file.name,
        ext=row.file.ext,
        size_bytes=row.file.size_bytes,
        modified_at=row.file.modified_at,
        selected=row.selected,
        excluded=row.excluded,
        collect_state=str(row.collect_state),
        object_key=row.object_key,
        source_hash=row.source_hash,
    )


def _dump(value: Any) -> dict[str, Any]:
    """dataclass → 평범한 dict. 열거형은 문자열로 낮춘다 — JSON 에는 그것뿐이다."""
    import dataclasses
    from enum import Enum

    def lower(item: Any) -> Any:
        if dataclasses.is_dataclass(item) and not isinstance(item, type):
            return {k: lower(v) for k, v in dataclasses.asdict(item).items()}
        if isinstance(item, Enum):
            return str(item)
        if isinstance(item, (list, tuple)):
            return [lower(x) for x in item]
        if isinstance(item, dict):
            return {k: lower(v) for k, v in item.items()}
        return item

    return lower(value)


__all__ = ["PREFIX", "create_app"]
