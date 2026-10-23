"""app-api에서 제공하는 컴포넌트별 Swagger UI와 OpenAPI 중계."""

from __future__ import annotations

import json
import logging
import time
from copy import deepcopy
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from .gateway.config import ComponentDefinition

logger = logging.getLogger(__name__)


def _component_label(component: ComponentDefinition) -> str:
    """Gateway가 실제로 호출하는 서비스의 포트를 문서 선택 목록에 표시한다."""
    url = urlsplit(component.base_url)
    port = url.port or {"http": 80, "https": 443}.get(url.scheme)
    name = component.name.replace("-", " ").title()
    return f"{name} (:{port})" if port is not None else name


class SwaggerSpecs:
    """컴포넌트 OpenAPI를 조회하고 마지막 정상 응답을 컴포넌트별로 보관한다."""

    def __init__(self, *, timeout: float, ttl: float) -> None:
        self._timeout = timeout
        self._ttl = ttl
        self._cache: dict[str, tuple[float, dict[str, Any]]] = {}

    async def get(
        self,
        component: ComponentDefinition,
        *,
        api_prefix: str,
        client: httpx.AsyncClient,
    ) -> dict[str, Any] | None:
        cached = self._cache.get(component.name)
        if cached and time.monotonic() - cached[0] < self._ttl:
            return deepcopy(cached[1])

        fetched = await self._fetch(component, client)
        if fetched is not None:
            fetched["servers"] = [
                {
                    "url": f"{api_prefix}{component.gateway_prefix}",
                    "description": f"App API → {_component_label(component)} (upstream)",
                }
            ]
            self._cache[component.name] = (time.monotonic(), fetched)
            return deepcopy(fetched)

        return deepcopy(cached[1]) if cached else None

    async def _fetch(
        self,
        component: ComponentDefinition,
        client: httpx.AsyncClient,
    ) -> dict[str, Any] | None:
        url = f"{component.base_url}{component.openapi_path}"
        try:
            response = await client.get(url, timeout=self._timeout)
            if response.status_code != 200:
                logger.warning(
                    "컴포넌트 OpenAPI 조회 실패: component=%s status=%s",
                    component.name,
                    response.status_code,
                )
                return None
            schema = response.json()
        except httpx.HTTPError as exc:
            logger.warning(
                "컴포넌트 OpenAPI 요청 실패: component=%s error=%s",
                component.name,
                type(exc).__name__,
            )
            return None
        except ValueError:
            logger.warning("컴포넌트 OpenAPI JSON 파싱 실패: component=%s", component.name)
            return None

        if not isinstance(schema, dict) or not isinstance(schema.get("paths"), dict):
            logger.warning("컴포넌트 OpenAPI 형식 오류: component=%s", component.name)
            return None
        return schema


def build_swagger_router(
    app: FastAPI,
    components: tuple[ComponentDefinition, ...],
    *,
    api_prefix: str,
    timeout: float,
    cache_ttl: float,
) -> APIRouter:
    """컴포넌트 선택형 Swagger UI와 스키마 중계 endpoint를 구성한다."""

    router = APIRouter(include_in_schema=False)
    by_name = {component.name: component for component in components}
    specs = SwaggerSpecs(timeout=timeout, ttl=cache_ttl)
    urls = [{"name": "App API", "url": "/docs/specs/app-api"}]
    urls.extend(
        {"name": _component_label(component), "url": f"/docs/specs/{component.name}"}
        for component in components
    )

    @router.get("/docs", response_class=HTMLResponse)
    async def swagger_ui() -> HTMLResponse:
        return _swagger_ui_html(title=f"{app.title} - Swagger UI", urls=urls)

    @router.get("/docs/specs/app-api", response_class=JSONResponse)
    async def app_api_schema() -> JSONResponse:
        schema = deepcopy(app.openapi())
        # app-api 경로에는 이미 API prefix가 포함되어 있으므로 servers를 덧붙이지 않는다.
        schema.pop("servers", None)
        return JSONResponse(schema)

    @router.get("/docs/specs/{component_name}", response_class=JSONResponse)
    async def component_schema(component_name: str, request: Request) -> JSONResponse:
        component = by_name.get(component_name)
        if component is None:
            raise HTTPException(status_code=404, detail="등록되지 않은 컴포넌트입니다.")

        schema = await specs.get(
            component,
            api_prefix=api_prefix,
            client=request.app.state.http_client,
        )
        if schema is None:
            raise HTTPException(
                status_code=503,
                detail=f"{component.name} OpenAPI를 불러올 수 없습니다.",
            )
        return JSONResponse(schema)

    return router


def _swagger_ui_html(*, title: str, urls: list[dict[str, str]]) -> HTMLResponse:
    """단일 문서용 `url` 없이 다중 문서 선택형 Swagger UI를 만든다."""

    options = json.dumps(urls, ensure_ascii=False)
    primary_name = next(
        (item["name"] for item in urls if item["url"] == "/docs/specs/connector"),
        "App API",
    )
    return HTMLResponse(
        f"""<!DOCTYPE html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
  <link rel="shortcut icon" href="https://fastapi.tiangolo.com/img/favicon.png">
  <title>{title}</title>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-standalone-preset.js"></script>
  <script>
    SwaggerUIBundle({{
      dom_id: "#swagger-ui",
      urls: {options},
      "urls.primaryName": {json.dumps(primary_name)},
      layout: "StandaloneLayout",
      deepLinking: true,
      showExtensions: true,
      showCommonExtensions: true,
      presets: [
        SwaggerUIBundle.presets.apis,
        SwaggerUIStandalonePreset
      ]
    }})
  </script>
</body>
</html>"""
    )


__all__ = ["SwaggerSpecs", "build_swagger_router"]
