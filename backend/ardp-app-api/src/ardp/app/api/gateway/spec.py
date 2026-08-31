"""중계하는 컴포넌트의 OpenAPI 를 접두사 아래 얹는다.

── 왜 얹는가 ────────────────────────────────────────────────────────
중계는 접두사 아래를 통째로 넘기는 와일드카드다. 그래서 `ardp-app-api` 가 스스로 아는
것은 `/api/v1/data-connector/{rest}` 한 줄뿐이고, 그것만 내보이면 `/docs` 를 연 사람도
「무엇을 부를 수 있는가」를 읽지 못한다. 각 컴포넌트는 자기 OpenAPI 를 «자기가» 낸다.
그것을 받아 접두사를 붙여 얹으면 와일드카드 자리에 진짜 경로가 들어온다.

── 어디서 받는가 — HTTP 다 ─────────────────────────────────────────
주소는 이미 `.env` 에 있고(`ARDP_<이름>_URL`), 그것 말고 다른 결합을 만들지 않는다.
리포의 파일을 읽으면 컴포넌트가 «파일»로 붙어 「교체 = `.env` 한 줄」이 거짓이 된다.

**컴포넌트가 안 떠 있으면 그 절만 빠지고 와일드카드가 남는다.** `ardp-app-api` 는 그대로
뜬다 — 형제가 하나도 없어도 자기 혼자 서는 것이 대전제다. 그래서 실패는 «없음»으로
다루지 예외로 올리지 않는다.

계약 파일(`make codegen`)은 이 모듈의 합치는 함수만 쓰고 스펙은 리포에서 읽는다
(`tools/export_openapi.py`). 계약을 뽑는 데 형제가 떠 있어야 한다면 CI 의 계약 검사가
«가끔 도는 것»이 된다.
"""

from __future__ import annotations

import time
from copy import deepcopy
from typing import Any

import httpx

#: 받아 둔 스펙을 다시 쓰는 시간. 컴포넌트가 배포될 때마다 바뀔 수 있으므로 무한히
#: 들고 있지 않고, /docs 한 번에 형제를 네 번 부르지도 않을 만큼은 들고 있는다.
#: 실패도 «같이» 캐시한다 — 안 뜬 컴포넌트가 있어도 문서가 매번 느려지지 않게.
CACHE_TTL_S = 60.0


def namespace(tag: str) -> str:
    """중계 태그를 스키마 이름 접두사로. `data-connector` → `DataConnector`."""
    return "".join(part.capitalize() for part in tag.replace("_", "-").split("-") if part)


def rewrite_refs(node: Any, rename: dict[str, str]) -> Any:
    """`$ref` 가 가리키는 스키마 이름을 바꾼 이름으로 옮긴다."""
    if isinstance(node, dict):
        moved: dict[str, Any] = {}
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                name = value.rsplit("/", 1)[-1]
                moved[key] = f"#/components/schemas/{rename[name]}" if name in rename else value
            else:
                moved[key] = rewrite_refs(value, rename)
        return moved
    if isinstance(node, list):
        return [rewrite_refs(item, rename) for item in node]
    return node


def merge_component(
    schema: dict[str, Any],
    *,
    tag: str,
    prefix: str,
    api_prefix: str,
    spec: dict[str, Any],
) -> None:
    """컴포넌트 스펙을 접두사 아래에 얹고, 그 자리의 와일드카드를 걷는다.

    스키마와 operationId 에 컴포넌트 이름을 붙인다. `ConnectionOut` 같은 평범한 이름은
    컴포넌트마다 나오므로, 안 붙이면 나중에 붙는 컴포넌트가 앞의 것을 조용히 덮어쓴다.
    """
    space = namespace(tag)
    source = spec.get("components", {}).get("schemas", {})
    rename = {name: f"{space}_{name}" for name in source}

    schemas = schema.setdefault("components", {}).setdefault("schemas", {})
    for name, definition in source.items():
        schemas[rename[name]] = rewrite_refs(definition, rename)

    # 진짜 경로가 들어오면 와일드카드는 「부를 수 없는 경로」로만 남는다.
    schema["paths"].pop(f"{api_prefix}{prefix}/{{rest}}", None)

    for path, methods in spec.get("paths", {}).items():
        merged: dict[str, Any] = {}
        for method, operation in rewrite_refs(methods, rename).items():
            if isinstance(operation, dict):
                operation["tags"] = [tag]
                if "operationId" in operation:
                    operation["operationId"] = f"{tag}_{operation['operationId']}"
            merged[method] = operation
        schema["paths"][f"{api_prefix}{prefix}{path}"] = merged


def merged_schema(
    base: dict[str, Any],
    routes: tuple[tuple[str, str, str], ...],
    api_prefix: str,
    specs: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """`ardp-app-api` 자기 스키마 위에 받아 온 컴포넌트 스펙을 얹은 «사본»을 돌려준다.

    사본인 이유 — FastAPI 는 자기 스키마를 한 번 만들어 들고 있다. 그것을 직접 고치면
    다음 요청은 「이미 얹힌 것」 위에 또 얹게 되고, 컴포넌트가 내려가도 옛 경로가 남는다.
    """
    schema = deepcopy(base)
    for prefix, base_url, tag in routes:
        spec = specs.get(base_url)
        if spec:
            merge_component(schema, tag=tag, prefix=prefix, api_prefix=api_prefix, spec=spec)
    return schema


class ComponentSpecs:
    """컴포넌트가 «지금» 내는 OpenAPI 를 모아 둔다.

    못 받은 것은 `None` 으로 기억한다 — 안 뜬 형제 때문에 문서를 열 때마다 기다리지
    않게. 「지금 없다」와 「아직 안 물어봤다」는 다른 사건이다.
    """

    def __init__(self, timeout: float, ttl: float = CACHE_TTL_S) -> None:
        self._timeout = timeout
        self._ttl = ttl
        self._cache: dict[str, tuple[float, dict[str, Any] | None]] = {}

    async def collect(self, routes: tuple[tuple[str, str, str], ...]) -> dict[str, dict[str, Any]]:
        """중계 표의 컴포넌트마다 스펙을 받아 `주소 → 스펙` 으로 돌려준다."""
        found: dict[str, dict[str, Any]] = {}
        for _prefix, base_url, _tag in routes:
            spec = await self._of(base_url)
            if spec is not None:
                found[base_url] = spec
        return found

    async def _of(self, base_url: str) -> dict[str, Any] | None:
        cached = self._cache.get(base_url)
        if cached and time.monotonic() - cached[0] < self._ttl:
            return cached[1]

        spec = await self._fetch(base_url)
        self._cache[base_url] = (time.monotonic(), spec)
        return spec

    async def _fetch(self, base_url: str) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.get(f"{base_url}/openapi.json")
            if response.status_code != 200:
                return None
            spec = response.json()
        except (httpx.HTTPError, ValueError):
            # 안 떠 있거나, 떠 있어도 OpenAPI 를 안 내는 컴포넌트다. 둘 다 「없음」이다.
            return None
        return spec if isinstance(spec, dict) and "paths" in spec else None


__all__ = [
    "CACHE_TTL_S",
    "ComponentSpecs",
    "merge_component",
    "merged_schema",
    "namespace",
    "rewrite_refs",
]
