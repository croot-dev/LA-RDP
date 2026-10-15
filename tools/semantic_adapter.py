#!/usr/bin/env python3
"""의미 분석 «임시 어댑터» — 우리 계약(DC-IF-001)을 외주 이미지 형식으로 옮긴다.

외주 의미 분석 이미지(`prod-20261014`)가 계약과 네 군데 어긋나서 오케스트레이터가 보낼 수
없다 (`backend/ardp-domain-context-semantic/docs/README.md`). 외주가 고칠 때까지 이 어댑터가
사이에 선다. 오케스트레이터는 그대로이고 `.env` 의 ARDP_DOMAIN_CONTEXT_SEMANTIC_URL 이 여기를
가리킨다. 외주가 고치면 그 한 줄을 되돌리고 compose 의 `semantic-adapter` 서비스를 지운다.

    GET  /health                          200 — 외주 이미지에 /health 가 없어서 대신 답한다
    POST /v1/semantic_analysis/execute     우리 계약으로 받아서
         1. input_uri(extractor 의 document.json)와 같은 폴더의 blocks.jsonl 을
            output_uri 밑으로 복사
            — 외주는 «run UUID 로 끝나는 폴더 바로 밑»에서 두 파일을 찾는다. output_uri 가 그 폴더다
              (`…/5/{run_id}/`). gov.json 은 오케스트레이터가 이미 거기 놓았다
         2. 외주 POST /v1/semantic/execute
              { input_uri: output_uri, output_uri: output_uri + "semantic/",
                callback_url, properties: {} }
         3. 외주의 응답 코드를 그대로 돌려준다

콜백은 외주가 받은 `callback_url` 로 직접 보낸다. 외주의 `output_uri` 는 우리가 준 프리픽스 밑
(`…/5/{run_id}/semantic/…`)이라 오케스트레이터가 받아들인다.

**임시다 — 계보상 «원본 그대로 전달» 원칙에서 벗어난다** (extractor 산출물을 복사한다).
S3 자격증명은 `.env` 의 ARDP_S3_* 를 환경으로 읽는다 (fake_processor 와 같다).

    python tools/semantic_adapter.py 9102 --host 0.0.0.0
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

COMPONENT = "ardp-domain-context-semantic"
VERSION = "adapter-0.1.0"
RUN = "semantic_analysis"
#: 외주가 «run 폴더 바로 밑»에서 찾는 추출 결과 두 장.
BUNDLE = ("document.json", "blocks.jsonl")

_S3: Any = None


def _s3() -> Any:
    global _S3
    if _S3 is None:
        import boto3  # 표준 라이브러리 원칙의 예외 — S3 서버 쪽 복사가 이 어댑터의 일이다

        _S3 = boto3.client(
            "s3",
            endpoint_url=os.environ["ARDP_S3_ENDPOINT"],
            aws_access_key_id=os.environ.get("ARDP_S3_ACCESS_KEY", ""),
            aws_secret_access_key=os.environ.get("ARDP_S3_SECRET_KEY", ""),
            region_name=os.environ.get("ARDP_S3_REGION", "us-east-1"),
        )
    return _S3


def _split(uri: str) -> tuple[str, str]:
    if not uri.startswith("s3://"):
        raise ValueError(f"s3 URI 가 아니다: {uri!r}")
    bucket, _, key = uri[len("s3://") :].partition("/")
    return bucket, key


def stage(input_uri: str, output_uri: str) -> None:
    """extractor 의 두 파일을 output_uri 밑으로 서버 쪽 복사한다. 같은 자리에 다시 해도 같다."""
    folder = input_uri.rsplit("/", 1)[0] + "/" if not input_uri.endswith("/") else input_uri
    source_bucket, source_prefix = _split(folder)
    target_bucket, target_prefix = _split(output_uri)
    for name in BUNDLE:
        _s3().copy_object(
            Bucket=target_bucket,
            Key=target_prefix + name,
            CopySource={"Bucket": source_bucket, "Key": source_prefix + name},
        )


def translate(body: dict[str, Any]) -> dict[str, Any]:
    """우리 계약 본문 → 외주 본문."""
    output_uri = body["output_uri"]
    return {
        "input_uri": output_uri,
        "output_uri": output_uri + "semantic/",
        "callback_url": body["callback_url"],
        #: 외주는 `parameters` 를 모르고 `properties` 만 읽는다. 기본값으로 돌린다.
        "properties": {},
    }


class Handler(BaseHTTPRequestHandler):
    upstream = ""

    def _reply(self, code: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802 — http.server 의 이름
        if self.path == "/health":
            self._reply(
                200,
                {
                    "status": "ok",
                    "component": COMPONENT,
                    "component_version": VERSION,
                    "runs": [RUN],
                },
            )
            return
        self._reply(404, {"detail": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path.split("?")[0] != f"/v1/{RUN}/execute":
            self._reply(404, {"detail": f"이 어댑터는 /v1/{RUN}/execute 만 연다"})
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            stage(body["input_uri"], body["output_uri"])
        except (KeyError, ValueError) as exc:
            self._reply(422, {"detail": f"본문이 계약과 다르다: {exc}"})
            return
        except Exception as exc:  # noqa: BLE001 — S3 사정은 다시 보내면 될 수 있다
            self._reply(503, {"detail": f"추출 결과를 옮기지 못했다: {type(exc).__name__}: {exc}"})
            return
        request = urllib.request.Request(
            f"{self.upstream.rstrip('/')}/v1/semantic/execute",
            json.dumps(translate(body)).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                code, text = response.status, response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            code, text = exc.code, exc.read().decode("utf-8")
        except urllib.error.URLError as exc:
            self._reply(503, {"detail": f"외주 이미지에 닿지 않는다: {exc.reason}"})
            return
        self.log_message("upstream %s %s", code, text[:200])
        self._reply(
            202 if code == 202 else code,
            {"accepted": code == 202, "component_version": VERSION, "upstream": text[:500]},
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="의미 분석 임시 어댑터 (DC-IF-001 → 외주 형식)")
    parser.add_argument("port", type=int, nargs="?", default=9102)
    parser.add_argument("--host", default="127.0.0.1", help="바인드 주소. compose 서비스면 0.0.0.0")
    args = parser.parse_args(argv)
    upstream = os.environ.get("ARDP_SEMANTIC_ADAPTER_UPSTREAM_URL", "")
    if not upstream:
        print("ARDP_SEMANTIC_ADAPTER_UPSTREAM_URL 이 비어 있다 — 외주 이미지 주소", file=sys.stderr)
        return 2
    Handler.upstream = upstream
    print(f"semantic-adapter :{args.port} → {upstream}", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
