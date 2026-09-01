"""`ardp-app-api` 의 OpenAPI 를 파일로 생성한다 — 프론트 타입의 출처.

`--check` 는 지금 코드에서 만든 스키마와 커밋된 파일을 비교하고, 다르면 1 을 낸다.
CI 가 「응답 모델을 바꿨는데 계약을 안 뽑았다」를 잡는 자리다.

계약 생성에 외부 인프라는 물론 **형제 컴포넌트도 필요하지 않다** — 리포에 받아 둔
스펙만 읽는다. 형제가 떠 있어야 계약이 뽑히면 CI 의 계약 검사가 「가끔 도는 것」이 된다.

── 합치는 코드가 «여기» 있는 이유 (2026-09-01) ─────────────────────
전에는 `ardp.app.api.gateway.spec` 이 이 일을 했다. PR #20 이 그 모듈을 지우고
`swagger.py`(런타임에 컴포넌트 스펙을 «따로» 띄우는 Swagger UI)로 갈아탔다.

런타임의 답은 그것으로 됐지만 **정적 계약은 여전히 하나여야 한다** — 프론트의
`schema.d.ts` 는 문서 하나에서 나온다. 합치지 않으면 `ardp-app-api` 자기 스키마에는
`/api/v1/health` 한 줄뿐이라 프론트 타입이 통째로 비어 버린다.

그래서 합치는 일을 **런타임이 아니라 빌드 시점의 일**로 옮겼다. `ardp-app-api` 는
런타임에 아무것도 합치지 않고, 이 도구가 커밋된 스펙들을 얹어 계약 하나를 만든다.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import httpx
from src.gateway.config import ComponentDefinition, GatewaySettings, configured_components
from src.main import API_PREFIX, create_app
from src.swagger import SwaggerSpecs

REPO_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_OUT = REPO_ROOT / "contracts" / "openapi.json"

#: 컴포넌트가 준 OpenAPI 를 «우리가» 받아 둔 자리.
#:
#: 컴포넌트 폴더가 아니라 여기인 이유 — 컴포넌트는 리포 밖으로 나갈 수 있다(외주
#: 컨테이너가 그렇다). 그때 경로가 깨지면 계약 생성이 «그 컴포넌트가 여기 있을 때만»
#: 도는 것이 된다. 받아 두는 것은 우리 일이고, 자리도 우리 것이어야 한다.
#:
#: 갱신은 `--pull` 이다 (컴포넌트가 떠 있을 때 한 번).
SPEC_DIR = REPO_ROOT / "contracts" / "components"


def spec_path(component: ComponentDefinition) -> Path:
    return SPEC_DIR / f"{component.name}.openapi.json"


def namespace(name: str) -> str:
    """컴포넌트 이름을 스키마 이름 접두사로. `data-connector` → `DataConnector`."""
    return "".join(part.capitalize() for part in name.replace("_", "-").split("-") if part)


def rewrite_refs(node: Any, rename: dict[str, str]) -> Any:
    """`$ref` 가 가리키는 스키마 이름을 바꾼 이름으로 옮긴다."""
    if isinstance(node, dict):
        moved: dict[str, Any] = {}
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                ref = value.rsplit("/", 1)[-1]
                moved[key] = f"#/components/schemas/{rename[ref]}" if ref in rename else value
            else:
                moved[key] = rewrite_refs(value, rename)
        return moved
    if isinstance(node, list):
        return [rewrite_refs(item, rename) for item in node]
    return node


def merge_component(
    schema: dict[str, Any],
    *,
    component: ComponentDefinition,
    api_prefix: str,
    spec: dict[str, Any],
) -> None:
    """컴포넌트 스펙을 그 컴포넌트의 접두사 아래에 얹는다.

    스키마와 operationId 에 컴포넌트 이름을 붙인다. `ConnectionOut` 같은 평범한 이름은
    컴포넌트마다 나오므로, 안 붙이면 나중에 붙는 컴포넌트가 앞의 것을 조용히 덮어쓴다.
    """
    space = namespace(component.name)
    source = spec.get("components", {}).get("schemas", {})
    rename = {name: f"{space}_{name}" for name in source}

    schemas = schema.setdefault("components", {}).setdefault("schemas", {})
    for name, definition in source.items():
        schemas[rename[name]] = rewrite_refs(definition, rename)

    #: 진짜 경로가 들어오면 와일드카드는 「부를 수 없는 경로」로만 남는다.
    schema["paths"].pop(f"{api_prefix}{component.gateway_prefix}/{{rest}}", None)

    for path, methods in spec.get("paths", {}).items():
        merged: dict[str, Any] = {}
        for method, operation in rewrite_refs(methods, rename).items():
            if isinstance(operation, dict):
                operation["tags"] = [component.name]
                if "operationId" in operation:
                    operation["operationId"] = f"{component.name}_{operation['operationId']}"
            merged[method] = operation
        schema["paths"][f"{api_prefix}{component.gateway_prefix}{path}"] = merged


def render() -> str:
    """`ardp-app-api` 스키마에 받아 둔 컴포넌트 스펙을 얹어 JSON 문자열로."""
    schema = deepcopy(create_app().openapi())

    for component in configured_components(GatewaySettings()):
        source = spec_path(component)
        if not source.exists():
            continue
        merge_component(
            schema,
            component=component,
            api_prefix=API_PREFIX,
            spec=json.loads(source.read_text(encoding="utf-8")),
        )

    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """명령행 인자를 파싱한다."""
    parser = argparse.ArgumentParser(prog="export_openapi")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="생성물이 최신인지만 본다")
    parser.add_argument(
        "--pull",
        action="store_true",
        help="떠 있는 컴포넌트에서 OpenAPI 를 받아 contracts/components/ 에 넣는다",
    )
    return parser.parse_args(argv)


def pull() -> int:
    """떠 있는 컴포넌트에서 스펙을 받아 둔다.

    받은 것은 «우리 형식»(키 정렬 · 들여쓰기 2)으로 저장한다. 컴포넌트가 직렬화 방식을
    바꿨다는 이유로 diff 가 통째로 빨개지면, 「무엇이 바뀌었나」를 읽을 수 없다.
    """
    settings = GatewaySettings()
    components = configured_components(settings)
    if not components:
        print("받아 둘 컴포넌트가 없다 — 중계 표가 비었다", file=sys.stderr)
        return 1

    #: ttl=0 — 받아오는 명령이므로 캐시를 보지 않는다.
    specs = SwaggerSpecs(timeout=settings.component_spec_timeout_s, ttl=0.0)

    async def collect() -> dict[str, dict[str, Any] | None]:
        async with httpx.AsyncClient() as client:
            return {
                c.name: await specs.get(c, api_prefix=API_PREFIX, client=client) for c in components
            }

    found = asyncio.run(collect())

    failed = False
    for component in components:
        spec = found.get(component.name)
        if spec is None:
            print(
                f"못 받았다: {component.name} ← {component.base_url}"
                f"{component.openapi_path} (안 떠 있다)",
                file=sys.stderr,
            )
            failed = True
            continue
        target = spec_path(component)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"{component.name}: {len(spec.get('paths', {}))} paths → {target}")

    if failed:
        print("일부를 못 받았다 — 그 컴포넌트를 띄우고 다시 부른다", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    """OpenAPI 파일을 생성하거나 기존 파일이 최신인지 검사한다."""
    # Windows 콘솔이 CP949를 사용하는 경우에도 한글 메시지를 안전하게 출력한다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = parse_args()

    if args.pull:
        return pull()

    content = render()

    if args.check:
        if not args.out.exists():
            print(f"계약이 없다: {args.out} — make codegen 을 돌린다", file=sys.stderr)
            return 1
        if args.out.read_text(encoding="utf-8") != content:
            print(
                f"계약이 최신이 아니다: {args.out}\n"
                "응답 모델을 바꿨으면 `make codegen` 을 돌리고 생성물을 같이 커밋한다",
                file=sys.stderr,
            )
            return 1
        print(f"ok: {args.out}")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(content, encoding="utf-8")
    print(f"{len(json.loads(content)['paths'])} paths → {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
