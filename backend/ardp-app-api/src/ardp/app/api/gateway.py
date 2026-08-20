"""중계 — **접두사 하나로 통째로 지나간다.**

    /api/v1/data-connector/…  ──▶  ARDP_CONNECTOR_URL/data-connector/…
    /api/v1/governance/…      ──▶  ARDP_GOVERNANCE_URL/governance/…
    /api/v1/packager/…        ──▶  ARDP_PACKAGER_URL/packager/…
    /api/v1/jobs/definitions/… ─▶  ARDP_ORCHESTRATOR_URL/jobs/definitions/…

── 왜 경로를 «하나씩» 적지 않는가 ──────────────────────────────────
적어 두면 컴포넌트가 엔드포인트를 하나 늘릴 때마다 여기도 고쳐야 하고,
**안 고치면 그 경로는 「없는 것」이 된다.** 화면 개발자는 백엔드가 만들었다는데
404 를 받고, 원인이 이 파일에 있다는 것을 아무도 떠올리지 못한다.

접두사만 알면 그 사고가 없다. 컴포넌트가 무엇을 여는지는 **컴포넌트가 안다** —
그것이 「계약은 컴포넌트가 소유한다」(ADR 0009 §3)의 실제 모습이다.

**대가** — `openapi.json` 에 개별 경로가 남지 않는다. 프론트가 「무엇을 부를 수
있는가」를 생성된 타입에서 못 읽는다. ADR 0009 §2 가 catch-all 을 안 쓴 이유가
그것이었고, 이 파일은 그 결정을 뒤집는다. 갚는 방법은
`docs/adr/0015-…` 와 각 컴포넌트의 `drift.md` 에 적는다.

── 여기가 «하지 않는» 것 ───────────────────────────────────────────
본문을 열지 않는다. 경로를 해석하지 않는다. 공급자로 분기하지 않는다.
컴포넌트의 4xx 는 그대로 4xx 로 올리고, 닿지 못하면 502 를 낸다.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic_settings import BaseSettings, SettingsConfigDict

#: 브라우저가 쓸 수 있는 메서드. `TRACE` 처럼 쓰지 않는 것은 열지 않는다.
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")


class GatewaySettings(BaseSettings):
    """중계 대상의 주소. **소스는 루트 `.env` 하나다** (규칙 2).

    ── 기본값을 두지 않는 이유 ─────────────────────────────────────
    `"http://localhost:8100"` 같은 기본값을 적어 두면 그것이 **코드에 박힌 주소**가
    되고, 「컴포넌트 교체 = `.env` 한 줄」이라는 말이 그 순간 거짓이 된다.
    더 나쁜 것은 `.env` 에 키를 안 넣어도 조용히 뜬다는 것이다 — 로컬에서는
    돌고 배포하면 엉뚱한 데를 부른다.

    **없으면 기동 시점에 죽는다.** 「설정이 빠졌다」는 배포 전에 알아야 하는 사실이다.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    connector_url: str
    extractor_url: str
    domain_agent_url: str
    governance_url: str
    packager_url: str
    orchestrator_url: str
    outsourced_timeout_s: float


#: 접두사 → 설정 필드. **표 한 줄이 컴포넌트 하나다.**
#:
#: 여기 없는 접두사는 열리지 않는다 — 그것이 「무엇을 중계하는가」의 전부다.
#: `/jobs` · `/jobs/status`(작업 제출·폴링)는 **의도적으로 없다.** 그것은
#: 오케스트레이터가 컴포넌트에 직접 보내는 자리이고, 브라우저가 파이프라인
#: 단계를 띄울 이유가 없다 (ADR 0009 §5).
ROUTES: tuple[tuple[str, str, str], ...] = (
    ("/data-connector", "connector_url", "data-connector"),
    ("/governance", "governance_url", "governance"),
    ("/packager", "packager_url", "packager"),
    ("/jobs/definitions", "orchestrator_url", "jobs"),
)


class ComponentUnreachable(HTTPException):
    """컴포넌트가 응답하지 않는다. **502 다 — 우리 잘못이지 고객 입력 문제가 아니다.**

    500 으로 내면 화면은 「내가 잘못 눌렀나」와 「뒤가 죽었나」를 구분하지 못한다.
    """

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=502, detail=detail)


def build_gateway_router(settings: GatewaySettings | None = None) -> APIRouter:
    """접두사마다 catch-all 하나를 단다. **경로를 열거하지 않는다.**"""
    resolved = settings or GatewaySettings()
    router = APIRouter()

    for prefix, field, tag in ROUTES:
        base = str(getattr(resolved, field)).rstrip("/")
        router.add_api_route(
            f"{prefix}/{{rest:path}}",
            _bypass(base, prefix, resolved.outsourced_timeout_s),
            methods=list(METHODS),
            name=f"bypass_{tag}",
            summary=f"{prefix}/* → {field}",
            tags=[tag],
            response_model=None,
            #: 개별 경로가 아니라 «접두사»가 계약이다. 스키마에 와일드카드를
            #: 남겨 두면 프론트가 그것을 «부를 수 있는 경로»로 오해한다.
            include_in_schema=False,
        )
    return router


def _bypass(base: str, prefix: str, timeout: float):
    """요청을 «그대로» 옮긴다. 경로·본문·쿼리·헤더를 해석하지 않는다."""

    async def forward(request: Request, rest: str) -> Response:
        target = f"{base}{prefix}/{rest}" if rest else f"{base}{prefix}"
        body = await request.body()

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                upstream = await client.request(
                    request.method,
                    target,
                    content=body or None,
                    params=dict(request.query_params),
                    headers=_forwarded_headers(request),
                )
        except httpx.HTTPError as exc:
            #: 「지금 없다」와 「있는데 깨졌다」는 다른 사건이다. 앞엣것만 502 다.
            raise ComponentUnreachable(
                f"{prefix} 컴포넌트에 닿지 못했다 ({type(exc).__name__}) — {target}"
            ) from exc

        return _passthrough(upstream)

    return forward


#: 홉바이홉 헤더는 옮기지 않는다 — 옮기면 연결이 깨진다.
#: `host` 도 뺀다: 우리 호스트를 그대로 보내면 컴포넌트가 자기를 남으로 본다.
_HOP_BY_HOP = frozenset(
    {
        "host",
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
        "content-length",
    }
)


def _forwarded_headers(request: Request) -> dict[str, str]:
    """본문을 손대지 않듯 헤더도 손대지 않는다 — 홉바이홉만 뺀다.

    인증 헤더가 그대로 지나가야 컴포넌트가 「누가 불렀는가」를 알 수 있다.
    여기서 걸러 내면 인증이 `ardp-app-api` 에만 있고 뒤에는 없는 상태가 된다.
    """
    return {k: v for k, v in request.headers.items() if k.lower() not in _HOP_BY_HOP}


def _passthrough(upstream: httpx.Response) -> Response:
    """컴포넌트의 응답을 «그대로» 돌려준다.

    JSON 이 아니어도 그대로 보인다 — 우리가 JSON 으로 감싸면 컴포넌트가
    무엇을 돌려줬는지가 가려지고, 그것이 디버깅을 한 겹 어렵게 만든다.
    """
    media = upstream.headers.get("content-type", "")
    if media.startswith("application/json"):
        return JSONResponse(status_code=upstream.status_code, content=_json_of(upstream))
    return Response(
        status_code=upstream.status_code,
        content=upstream.content,
        media_type=media or None,
    )


def _json_of(upstream: httpx.Response) -> Any:
    try:
        return upstream.json()
    except ValueError:
        return {"detail": upstream.text[:500]}


__all__ = [
    "METHODS",
    "ROUTES",
    "ComponentUnreachable",
    "GatewaySettings",
    "build_gateway_router",
]
