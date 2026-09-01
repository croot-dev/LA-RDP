"""게이트웨이의 업스트림 HTTP 요청과 응답 변환을 담당한다."""

from __future__ import annotations

import logging

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import Response

logger = logging.getLogger(__name__)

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
        # httpx는 응답 본문을 자동으로 압축 해제하므로 원래 인코딩 헤더를 전달하지 않는다.
        "content-encoding",
    }
)


class ComponentUnreachable(HTTPException):
    """업스트림 컴포넌트에 연결할 수 없음을 나타낸다."""

    def __init__(self, component_name: str) -> None:
        super().__init__(
            status_code=502,
            detail=f"{component_name} 컴포넌트에 연결할 수 없습니다.",
        )


def create_forward_handler(component_name: str, base_url: str):
    """지정한 컴포넌트로 요청을 전달하는 FastAPI 핸들러를 생성한다."""

    async def forward(request: Request, rest: str) -> Response:
        # 접두사는 «게이트웨이 쪽 이름»이다 — 컴포넌트는 자기 경로를 루트에 서비스한다.
        # 붙인 채로 넘기면 계약(`/api/v1/data-connector/connections` → 커넥터의
        # `/connections`)과 어긋나 404 가 된다. 계약을 만드는 export_openapi 도
        # 「접두사 + 컴포넌트 경로」로 합친다.
        target = f"{base_url}/{rest}" if rest else base_url
        body = await request.body()

        try:
            upstream = await request.app.state.http_client.request(
                request.method,
                target,
                content=body or None,
                params=request.query_params.multi_items(),
                headers=_forwarded_request_headers(request),
            )
        except httpx.HTTPError as exc:
            # 내부 주소와 라이브러리 예외는 서버 로그에만 남기고 공개 응답에는 노출하지 않는다.
            logger.warning(
                "업스트림 컴포넌트 요청 실패: component=%s method=%s target=%s error=%s",
                component_name,
                request.method,
                target,
                type(exc).__name__,
            )
            raise ComponentUnreachable(component_name) from exc

        return _to_response(upstream)

    return forward


def _forwarded_request_headers(request: Request) -> list[tuple[bytes, bytes]]:
    """공통 요청 헤더 정책을 적용한다.

    인증 헤더 추가나 추적 ID 전파 등 횡단 관심사는 이 함수에서 확장한다.
    """
    return [
        (key, value)
        for key, value in request.headers.raw
        if key.decode().lower() not in _HOP_BY_HOP
    ]


def _to_response(upstream: httpx.Response) -> Response:
    """공통 응답 정책을 적용하고 업스트림 본문과 헤더를 보존한다."""
    response = Response(content=upstream.content, status_code=upstream.status_code)
    response.raw_headers = _forwarded_response_headers(upstream)
    return response


def _forwarded_response_headers(upstream: httpx.Response) -> list[tuple[bytes, bytes]]:
    """hop-by-hop 헤더를 제외한다. 공통 응답 헤더는 이 함수에서 확장한다."""
    return [
        (key, value)
        for key, value in upstream.headers.raw
        if key.decode().lower() not in _HOP_BY_HOP
    ]


__all__ = ["ComponentUnreachable", "create_forward_handler"]
