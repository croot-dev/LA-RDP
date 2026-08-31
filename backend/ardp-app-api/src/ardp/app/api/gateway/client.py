"""게이트웨이의 업스트림 HTTP 요청과 응답 변환을 담당한다."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response

# 요청을 업스트림으로 전달할 때 제거해야 하는 hop-by-hop 헤더 목록이다.
# Host와 Content-Length는 httpx가 대상 요청에 맞게 다시 생성한다.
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


class ComponentUnreachable(HTTPException):
    """업스트림 컴포넌트에 연결할 수 없음을 나타낸다."""

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=502, detail=detail)


def create_forward_handler(base_url: str, prefix: str, timeout: float):
    """지정한 컴포넌트로 요청을 전달하는 FastAPI 핸들러를 생성한다."""

    async def forward(request: Request, rest: str) -> Response:
        # 접두사는 «게이트웨이 쪽 이름»이다 — 컴포넌트는 자기 경로를 루트에 서비스한다.
        # 붙인 채로 넘기면 계약(`/api/v1/data-connector/connections` → 커넥터의
        # `/connections`)과 어긋나 404 가 된다. 계약을 만드는 export_openapi 도
        # 「접두사 + 컴포넌트 경로」로 합친다.
        target = f"{base_url}/{rest}" if rest else base_url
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
            raise ComponentUnreachable(
                f"{prefix} 컴포넌트에 연결할 수 없습니다. "
                f"({type(exc).__name__}) - {target}"
            ) from exc

        return _to_response(upstream)

    return forward


def _forwarded_headers(request: Request) -> dict[str, str]:
    """요청 헤더에서 hop-by-hop 헤더를 제외한다."""
    return {
        key: value
        for key, value in request.headers.items()
        if key.lower() not in _HOP_BY_HOP
    }


def _to_response(upstream: httpx.Response) -> Response:
    """업스트림의 상태 코드와 본문을 FastAPI 응답으로 변환한다."""
    media_type = upstream.headers.get("content-type", "")
    if media_type.startswith("application/json"):
        return JSONResponse(
            status_code=upstream.status_code,
            content=_json_body(upstream),
        )

    return Response(
        status_code=upstream.status_code,
        content=upstream.content,
        media_type=media_type or None,
    )


def _json_body(upstream: httpx.Response) -> Any:
    """JSON 파싱에 실패하면 제한된 길이의 원문을 오류 응답으로 반환한다."""
    try:
        return upstream.json()
    except ValueError:
        return {"detail": upstream.text[:500]}


__all__ = ["ComponentUnreachable", "create_forward_handler"]
