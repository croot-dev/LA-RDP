"""OpenAPI 계약 내보내기 — **손으로 두 번 적지 않기 위한 장치.**

    ardp-app-api 의 응답 모델  ──[이 스크립트]──▶  contracts/openapi.json
                                                        │
                                  frontend/packages/api-client/  (생성물)

`--check` 는 커밋된 계약이 현재 코드와 일치하는지 검사한다 (CI용).
어긋나면 실패한다 — 「계약을 바꿨는데 프론트에 안 알림」을 막는 유일한 장치다.

**인프라 없이 돌아야 한다.** 계약을 뽑는 데 DB 가 필요하면 CI 가 그것을 띄워야 하고,
그러면 계약 검사는 «가끔 도는 것»이 된다. 그래서 API 는 부팅을 첫 요청까지 미룬다.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ardp.app.api.main import create_app


def render() -> str:
    schema = create_app().openapi()
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    # 윈도우 콘솔 코드페이지(cp949)에서 한글 오류 메시지가 «출력 도중» 죽는 것을 막는다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="export_openapi")
    parser.add_argument("--out", type=Path, default=Path("contracts/openapi.json"))
    parser.add_argument("--check", action="store_true", help="커밋된 계약이 최신인지 검사만 한다")
    args = parser.parse_args()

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
    print(f"{args.out}: {len(json.loads(content)['paths'])} paths")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
