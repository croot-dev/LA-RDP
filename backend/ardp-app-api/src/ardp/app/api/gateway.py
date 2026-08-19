"""Gateway — **컴포넌트 API 를 프론트에 중계한다.**

프론트는 `ardp-app-api` 한 곳만 본다 (ADR 0004). 그래야 인증·관측·레이트리밋·에러 형식이
한 곳에서 정해지고, 컴포넌트의 주소가 브라우저 번들에 들어가지 않는다.

── 여기에 규칙이 «하나도» 없어야 하는 이유 ─────────────────────────
`ardp-app-api` 가 판단을 시작하면 「화면이 부를 때」와 「오케스트레이터가 부를 때」가 갈린다.
그러면 컴포넌트를 단위 테스트로 검증해 놓고도 화면에서 다르게 동작한다.
그래서 이 파일은 **본문을 열어 보지 않는다** — 그대로 넘기고 그대로 돌려준다.

── 스키마를 여기서 다시 적지 않는 이유 ─────────────────────────────
요청·응답의 모양은 **컴포넌트가 소유한다.** `ardp-app-api` 가 pydantic 모델로 다시 적으면
계약이 두 곳에 생기고, 컴포넌트가 필드를 하나 늘릴 때마다 `ardp-app-api` 도 고쳐야 한다.
고치지 않으면 `ardp-app-api` 가 «조용히» 필드를 떨어뜨린다 — 화면에서만 보이는 버그다.

프론트는 `features/*/schema.ts` 의 zod 로 경계에서 검증한다. 그것이 계약을
읽는 쪽의 방어이고, `ardp-app-api` 는 그 사이를 막지 않는다.

── 중계하지 «않는» 것 ──────────────────────────────────────────────
`/data-connector/step` 은 열지 않는다. 그것은 오케스트레이터가 단계를 보내는
자리이고, 브라우저가 파이프라인 단계를 직접 띄울 이유가 없다.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic_settings import BaseSettings, SettingsConfigDict


class GatewaySettings(BaseSettings):
    """중계 대상의 주소. 소스는 루트 `.env` 하나다 (ADR 0004).

    컴포넌트를 «교체»한다는 것은 이 한 줄을 바꾸는 것이다.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    connector_url: str = "http://localhost:8100"
    outsourced_timeout_s: float = 60.0


#: `ardp-app-api` 가 여는 경로 → 컴포넌트의 경로. **한 화면에서 읽히는 표로 둔다.**
#: 정의서(DC-API-001~008)의 URI 를 그대로 쓰므로 표 한 줄이 곧 정의서 한 줄이다.
CONNECTOR_ROUTES: tuple[tuple[str, str], ...] = (
    ("POST", "/data-connector/connections"),
    ("GET", "/data-connector/connections"),
    ("POST", "/data-connector/connections/{connection_id}/test"),
    ("POST", "/data-connector/specs"),
    ("GET", "/data-connector/specs"),
    ("POST", "/data-connector/scan"),
    ("GET", "/data-connector/scan/{scan_id}"),
    ("POST", "/data-connector/scan/{scan_id}/cancel"),
    ("POST", "/data-connector/spec-files"),
    ("POST", "/data-connector/spec-files/select"),
    ("POST", "/data-connector/spec-files/exclude"),
    ("POST", "/data-connector/apply"),
    ("POST", "/data-connector/collect"),
)


class ComponentUnreachable(HTTPException):
    """컴포넌트가 응답하지 않는다. **502 다 — 우리 잘못이지 고객 입력 문제가 아니다.**

    500 으로 내면 화면은 「내가 잘못 눌렀나」와 「뒤가 죽었나」를 구분하지 못한다.
    """

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=502, detail=detail)


def build_connector_router(settings: GatewaySettings | None = None) -> APIRouter:
    """표대로 라우트를 «만들어» 단다. 손으로 열두 번 적지 않는다."""
    resolved = settings or GatewaySettings()
    router = APIRouter(tags=["data-connector"])

    for method, path in CONNECTOR_ROUTES:
        router.add_api_route(
            path,
            _handler_for(resolved, method, path),
            methods=[method],
            name=_operation_name(method, path),
            summary=f"{method} {path} → DataConnector",
            response_model=None,
        )
    return router


def _operation_name(method: str, path: str) -> str:
    """생성된 클라이언트의 함수 이름이 된다. 경로가 그대로 읽히게 둔다."""
    slug = path.strip("/").replace("/", "_").replace("{", "").replace("}", "")
    return f"{method.lower()}_{slug}"


def _handler_for(settings: GatewaySettings, method: str, path: str):
    """경로 파라미터는 URL 에서 그대로 다시 만든다 — 값을 «해석»하지 않는다."""

    async def forward(request: Request) -> JSONResponse:
        target = f"{settings.connector_url.rstrip('/')}{request.url.path.split('/api/v1', 1)[-1]}"
        body: Any = None
        if method != "GET":
            raw = await request.body()
            body = raw or None

        try:
            async with httpx.AsyncClient(timeout=settings.outsourced_timeout_s) as client:
                response = await client.request(
                    method,
                    target,
                    content=body,
                    params=dict(request.query_params),
                    headers={"content-type": "application/json"},
                )
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(
                f"DataConnector 에 닿지 못했다 ({type(exc).__name__}) — {target}"
            ) from exc

        return JSONResponse(status_code=response.status_code, content=_json_of(response))

    forward.__name__ = f"forward_{method.lower()}"
    return forward


def _json_of(response: httpx.Response) -> Any:
    """컴포넌트가 JSON 이 아닌 것을 돌려주면 그대로 «보이게» 한다."""
    try:
        return response.json()
    except ValueError:
        return {"detail": response.text[:500]}


__all__ = ["CONNECTOR_ROUTES", "ComponentUnreachable", "GatewaySettings", "build_connector_router"]
