"""게이트웨이의 업스트림 요청 전달과 응답 변환."""

from __future__ import annotations

import logging

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import Response

logger = logging.getLogger(__name__)

#: 요청 · 응답 전달 시 제거하는 헤더. hop-by-hop 헤더에 더해 `host` · `content-length` 는
#: httpx 와 응답 객체가 전달 대상에 맞게 다시 생성하기 때문에 제외.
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
        # httpx 가 응답 본문을 자동 압축 해제하므로 원래 인코딩 헤더 전달 불가.
        "content-encoding",
    }
)


class ComponentUnreachable(HTTPException):
    """업스트림 컴포넌트 연결 실패. 502 응답."""

    def __init__(self, component_name: str) -> None:
        super().__init__(
            status_code=502,
            detail=f"{component_name} 컴포넌트에 연결할 수 없습니다.",
        )


def create_forward_handler(component_name: str, base_url: str):
    """`base_url` 로 요청을 그대로 전달하는 라우트 핸들러.

    Args:
        component_name: 로그와 502 응답에 표시할 컴포넌트 이름.
        base_url: 컴포넌트 내부 주소. 끝 `/` 없음.
    """

    async def forward(request: Request, rest: str) -> Response:
        # 게이트웨이 접두사는 떼고 전달. 컴포넌트는 자기 경로를 루트에서 제공하기 때문
        # (`/api/v1/data-connector/connections` → 커넥터 `/connections`).
        # 프론트 codegen 도 `접두사 + 컴포넌트 경로` 로 타입을 생성.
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
            # 내부 주소와 예외 정보는 서버 로그에만 기록. 공개 응답에 노출 금지.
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
    """업스트림에 전달할 요청 헤더. `_HOP_BY_HOP` 제외.

    인증 헤더 추가 · 추적 ID 전파 같은 공통 요청 정책의 확장 지점.
    """
    return [
        (key, value)
        for key, value in request.headers.raw
        if key.decode().lower() not in _HOP_BY_HOP
    ]


def _to_response(upstream: httpx.Response) -> Response:
    """업스트림 응답의 상태 코드 · 본문 · 헤더를 보존한 응답."""
    response = Response(content=upstream.content, status_code=upstream.status_code)
    response.raw_headers = _forwarded_response_headers(upstream)
    return response


def _forwarded_response_headers(upstream: httpx.Response) -> list[tuple[bytes, bytes]]:
    """클라이언트에 전달할 응답 헤더. `_HOP_BY_HOP` 제외. 공통 응답 헤더의 확장 지점."""
    return [
        (key, value)
        for key, value in upstream.headers.raw
        if key.decode().lower() not in _HOP_BY_HOP
    ]


__all__ = ["ComponentUnreachable", "create_forward_handler"]
