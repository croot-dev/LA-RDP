"""ardp-app-api의 OpenAPI 스키마를 파일로 생성한다.

생성된 파일은 프론트엔드 API 클라이언트 타입 생성에 사용한다.

``--check`` 옵션을 사용하면 현재 코드에서 생성한 스키마와 기존 파일을 비교한다.
두 스키마가 다르면 종료 코드 1을 반환하므로 CI에서 계약 변경 누락을 확인할 수 있다.

계약 생성 과정에서는 데이터베이스 등 외부 인프라에 연결하지 않는다.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from ardp.app.api.gateway.router import GatewaySettings, configured_routes
from ardp.app.api.gateway.spec import ComponentSpecs, merge_component
from ardp.app.api.main import API_PREFIX, create_app
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[1]

DEFAULT_OUT = REPO_ROOT / "docs" / "components" / "ardp-app-api" / "contracts" / "openapi.json"

#: 중계 표의 태그 → 그 컴포넌트가 준 OpenAPI 를 «우리가» 받아 둔 자리. 주소가 아니라
#: 리포 안의 자리이므로 `.env` 가 아니라 여기 있다. 없는 태그는 와일드카드로 남는다.
#:
#: 컴포넌트 폴더가 아니라 여기인 이유 — 컴포넌트는 리포 밖으로 나갈 수 있다(외주
#: 컨테이너가 그렇다). 그때 경로가 깨지면 계약 생성이 «그 컴포넌트가 여기 있을 때만»
#: 도는 것이 된다. 받아 두는 것은 우리 일이고, 자리도 우리 것이어야 한다.
#:
#: 갱신은 `--pull` 이다 (컴포넌트가 떠 있을 때 한 번). 파일을 읽는 것과 받아오는 것을
#: 나눈 이유는 **계약 생성에 형제가 떠 있어야 하면 CI 의 계약 검사가 「가끔 도는 것」이
#: 되기 때문**이다.
COMPONENT_SPECS: dict[str, Path] = {
    "data-connector": (
        REPO_ROOT / "docs" / "components" / "ardp-connector" / "contracts" / "openapi.json"
    ),
}


def default_output(env_file: Path | None = None) -> Path:
    return DEFAULT_OUT


def render() -> str:
    """`ardp-app-api` 스키마에 컴포넌트 스펙을 얹어 JSON 문자열로 직렬화한다."""
    schema = create_app().openapi()

    for prefix, _base_url, tag in configured_routes(GatewaySettings()):
        source = COMPONENT_SPECS.get(tag)
        if source is None or not source.exists():
            continue
        merge_component(
            schema,
            tag=tag,
            prefix=prefix,
            api_prefix=API_PREFIX,
            spec=json.loads(source.read_text(encoding="utf-8")),
        )

    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """명령행 인자를 파싱한다."""
    parser = argparse.ArgumentParser(prog="export_openapi")
    parser.add_argument("--out", type=Path, default=default_output())
    parser.add_argument("--check", action="store_true", help="커밋된 계약이 최신인지 검사만 한다")
    parser.add_argument(
        "--pull",
        action="store_true",
        help="떠 있는 컴포넌트에서 OpenAPI 를 받아 COMPONENT_SPECS 자리에 넣는다",
    )
    return parser.parse_args(argv)


def pull() -> int:
    """컴포넌트가 «지금» 내는 OpenAPI 를 받아 리포에 넣는다.

    합치는 것(계약 생성)과 나눠 둔다. 여기만 네트워크를 쓰고, 그래서 이것은 사람이
    가끔 부르는 명령이다 — `make codegen` 은 파일만 보므로 형제가 하나도 없어도 돈다.

    받은 것은 «우리 형식»(키 정렬 · 들여쓰기 2)으로 저장한다. 컴포넌트가 직렬화 방식을
    바꿨다는 이유로 diff 가 통째로 빨개지면, 「무엇이 바뀌었나」를 읽을 수 없다.
    """
    settings = GatewaySettings()
    specs = ComponentSpecs(settings.component_spec_timeout_s)
    routes = tuple(route for route in configured_routes(settings) if route[2] in COMPONENT_SPECS)
    if not routes:
        print("받아 둘 컴포넌트가 없다 — COMPONENT_SPECS 가 비었다", file=sys.stderr)
        return 1

    found = asyncio.run(specs.collect(routes))

    failed = False
    for _prefix, base_url, tag in routes:
        spec = found.get(base_url)
        target = COMPONENT_SPECS[tag]
        if spec is None:
            print(f"못 받았다: {tag} ← {base_url}/openapi.json (안 떠 있다)", file=sys.stderr)
            failed = True
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(spec, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"{tag}: {len(spec.get('paths', {}))} paths → {target}")

    if failed:
        print("일부를 못 받았다 — 그 컴포넌트를 띄우고 다시 부른다", file=sys.stderr)
        return 1
    return 0


def outputs(primary: Path) -> list[Path]:
    """계약이 나가는 **모든** 자리.

    `.env` 가 정한 자리(컴포넌트가 자기 계약을 갖는 곳)와 프론트 패키지 둘이다.
    복사를 «부르는 쪽»(Makefile)에 두면 `pnpm codegen` 처럼 make 를 거치지 않는
    실행에서 사본만 낡는다 — 그것이 어긋나는 순간은 아무도 모른다. 그래서 쓰는
    쪽이 한 번에 둘 다 쓴다.

    같은 자리를 두 번 쓰지 않는다 — `.env` 가 프론트 자리를 가리킬 수도 있다.
    """
    return [primary]


def emit(content: str, primary: Path) -> None:
    """렌더된 계약을 모든 자리에 쓴다."""
    for path in outputs(primary):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def write(output: Path) -> None:
    """OpenAPI 스키마를 생성한다 — 지정한 자리와 프론트 사본에 «같이»."""
    emit(render(), output)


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

    places = outputs(args.out)

    if args.check:
        # 한 자리만 보면 «두 자리 중 한쪽만 낡은» 상태가 그대로 통과한다.
        for path in places:
            if not path.exists():
                print(f"계약이 없다: {path} — make codegen 을 돌린다", file=sys.stderr)
                return 1
            if path.read_text(encoding="utf-8") != content:
                print(
                    f"계약이 최신이 아니다: {path}\n"
                    "응답 모델을 바꿨으면 `make codegen` 을 돌리고 생성물을 같이 커밋한다",
                    file=sys.stderr,
                )
                return 1
        print("ok: " + " · ".join(str(path) for path in places))
        return 0

    emit(content, args.out)
    print(f"{len(json.loads(content)['paths'])} paths → " + " · ".join(str(p) for p in places))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
