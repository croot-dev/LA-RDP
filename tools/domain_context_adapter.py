#!/usr/bin/env python3
"""도메인 컨텍스트 «임시 어댑터» — 우리 계약(DC-IF-001 · 002)을 외주 이미지 형식으로 옮긴다.

외주 `ardp-context-engine`(0.1.4)은 경로 · `/health` · `parameters` 가 계약과 맞지만, 입력 주소를
«파일»이 아니라 «폴더»로 받는다 (`backend/ardp-domain-context/docs/README.md`). 오케스트레이터는
앞 run 이 보고한 `output_uri`(파일)를 그대로 넘기므로 이 어댑터가 사이에 서서 폴더로 바꾼다.
`.env` 의 ARDP_DOMAIN_CONTEXT_SEMANTIC_URL · ARDP_DOMAIN_CONTEXT_RELATION_URL 이 여기를 가리킨다.
외주가 고치면 두 줄을 `http://domain-context:8102` 로 바꾸고 compose 의 `domain-context-adapter`
서비스를 지운다.

    GET  /health                        외주 /health 를 그대로 전달한다
    POST /v1/semantic_analysis/execute  input_uri ← output_uri
                                          (외주는 run UUID 로 끝나는 폴더를 요구한다)
                                        documents[].uri ← 그 파일의 폴더
                                          (document.json · blocks.jsonl 이 있는 곳)
    POST /v1/relation_analysis/execute  documents[].uri ← 그 파일의 폴더
                                          (의미 분석의 items.jsonl 이 있는 곳)

나머지 필드는 손대지 않는다. 콜백은 외주가 받은 `callback_url` 로 직접 보낸다.
S3 를 건드리지 않는다 — 주소만 바꾼다. 표준 라이브러리만 쓴다.

    python tools/domain_context_adapter.py 9102 --host 0.0.0.0
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

VERSION = "adapter-0.2.0"
RUNS = ("semantic_analysis", "relation_analysis")


def folder_of(uri: str) -> str:
    """파일 주소면 그 폴더, 이미 폴더(`/` 로 끝남)면 그대로."""
    return uri if uri.endswith("/") else uri.rsplit("/", 1)[0] + "/"


def translate(run: str, body: dict[str, Any]) -> dict[str, Any]:
    """우리 계약 본문 → 외주 본문. 바꾸는 것은 주소뿐이다."""
    out = dict(body)
    parameters = dict(body.get("parameters") or {})
    parameters["documents"] = [
        {**doc, "uri": folder_of(doc["uri"])} for doc in parameters.get("documents", [])
    ]
    out["parameters"] = parameters
    if run == "semantic_analysis":
        out["input_uri"] = body["output_uri"]
    return out


class Handler(BaseHTTPRequestHandler):
    upstream = ""

    def _reply(self, code: int, data: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code: int, payload: dict[str, Any]) -> None:
        self._reply(code, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def _forward(self, path: str, body: bytes | None) -> None:
        request = urllib.request.Request(
            f"{self.upstream.rstrip('/')}{path}",
            body,
            {"Content-Type": "application/json"} if body is not None else {},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                code, data = response.status, response.read()
        except urllib.error.HTTPError as exc:
            code, data = exc.code, exc.read()
        except urllib.error.URLError as exc:
            self._json(503, {"detail": f"외주 이미지에 닿지 않는다: {exc.reason}"})
            return
        self.log_message("upstream %s %s %s", path, code, data[:200].decode("utf-8", "replace"))
        self._reply(code, data)

    def do_GET(self) -> None:  # noqa: N802 — http.server 의 이름
        if self.path == "/health":
            self._forward("/health", None)
            return
        self._json(404, {"detail": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        run = next((r for r in RUNS if path == f"/v1/{r}/execute"), None)
        if run is None:
            self._json(404, {"detail": f"이 어댑터는 {[f'/v1/{r}/execute' for r in RUNS]} 만 연다"})
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            translated = translate(run, body)
        except (KeyError, TypeError, ValueError) as exc:
            self._json(422, {"detail": f"본문이 계약과 다르다: {exc}"})
            return
        self._forward(path, json.dumps(translated).encode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="도메인 컨텍스트 임시 어댑터 (DC-IF-001·002 → 외주 형식)"
    )
    parser.add_argument("port", type=int, nargs="?", default=9102)
    parser.add_argument("--host", default="127.0.0.1", help="바인드 주소. compose 서비스면 0.0.0.0")
    args = parser.parse_args(argv)
    upstream = os.environ.get("ARDP_DOMAIN_CONTEXT_ADAPTER_UPSTREAM_URL", "")
    if not upstream:
        print(
            "ARDP_DOMAIN_CONTEXT_ADAPTER_UPSTREAM_URL 이 비어 있다 — 외주 이미지 주소",
            file=sys.stderr,
        )
        return 2
    Handler.upstream = upstream
    print(f"domain-context-adapter :{args.port} → {upstream} ({VERSION})", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
