"""가짜 프로세서 — **이미지 없이 오케스트레이터를 끝까지 돌린다.**

`contracts/interface.md` §2.2 의 컨테이너 쪽 표면만 흉내낸다.

    GET  /health          200 {status, component, component_version, runs}
    POST /{run}/execute   202  →  잠시 뒤 callback_url 로 결과 POST
                          모르는 run 은 404

    python tools/fake_processor.py 9101              # 정상
    python tools/fake_processor.py 9101 --busy       # 늘 429 (백프레셔 경로)
    python tools/fake_processor.py 9101 --fail       # 늘 실패 콜백
    python tools/fake_processor.py 9101 --silent     # 콜백을 «안 보낸다» (스윕 경로)
    python tools/fake_processor.py 9101 --delay 5    # 5초 뒤 콜백
    python tools/fake_processor.py 9101 --runs main  # parse 를 «안 여는» 컴포넌트
    python tools/fake_processor.py 9101 --quiet-runs # /health 에 runs 를 안 싣는다
    python tools/fake_processor.py 9101 --host 0.0.0.0 --sample-dir tools/samples/extractor
                                                      # «대역» — 산출물을 S3 에 실제로 놓는다

── `--sample-dir` — 콜백만 하는 가짜에서 «산출물이 있는» 대역으로 ──────────────
진짜 extractor 가 오기 전에 리니지를 끝까지 보려면 S3 에 무언가가 «실제로» 있어야 한다.
`--sample-dir` 를 주면 `main` 은 입력 파일의 확장자에 맞는 샘플(로렌이 준 실제 산출물 —
plan.json · document.json · blocks.jsonl · 구성명세.json …)을 `output_uri` 밑에 그대로 올리고,
그 밖의 모듈(semantic_analysis · relation_analysis …)은 `stub.json` 한 장을 올린다.
콜백의 `component_version` 은 `stub+extract-0.5.3` 처럼 **대역임을 숨기지 않는다** —
팩의 execution 에 그대로 남아야 한다 (docs/architecture: #stubbed).
S3 자격증명은 `.env` 의 ARDP_S3_* 를 환경으로 읽는다 (interface.md §2.2). boto3 가 이때만 필요하다.

**표준 라이브러리만 쓴다.** `dagsterctl.py` 와 같은 이유 — 운영·검증 손잡이가
「어느 venv 에 무엇이 깔렸는가」에 묶이면 필요한 순간에 안 돈다.

`--silent` 가 있는 이유가 이 도구의 절반이다. 콜백 유실은 **조용한** 사고라서
일부러 만들어 보지 않으면 스윕이 도는지 영영 모른다.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "fake-0.1.0"

#: 입력 파일 확장자 → 샘플 폴더. 없는 확장자는 첫 번째(문서형)로 간다.
SAMPLE_BY_EXT = {
    "xlsm": "aoi-xlsm",
    "xlsx": "aoi-xlsm",
    "xls": "aoi-xlsm",
    "hwp": "travel-hwp",
    "hwpx": "tour-hwpx",
    "docx": "xcal5-docx",
    "doc": "xcal5-docx",
    "pdf": "xcal5-docx",
    "pptx": "xcal5-docx",
}
SAMPLE_DEFAULT = "xcal5-docx"
SPEC_FILE = "\uad6c\uc131\uba85\uc138.json"  # 구성명세.json — extractor 의 자기 manifest

#: 이 가짜가 «여는» 모듈. `POST /{run}/execute` 의 경로 세그먼트다.
#: 진짜 컴포넌트와 같이 «등록 안 된 이름은 404» — 조용히 성공시키지 않는다.
RUNS = ("main", "parse")


class Handler(BaseHTTPRequestHandler):
    options: argparse.Namespace

    def log_message(self, fmt: str, *args) -> None:  # noqa: A002
        print(f"  {self.address_string()} {fmt % args}", file=sys.stderr)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.split("?", 1)[0] == "/openapi.json":
            return self._send(200, _openapi(self.options))
        if self.path != "/health":
            return self._send(404, {"error": "없는 경로"})
        if self.options.busy:
            return self._send(429, {"status": "busy"}, {"Retry-After": "5"})
        body = {
            "status": "ok",
            "component": "fake",
            "component_version": VERSION,
        }
        if not self.options.quiet_runs:
            #: 계약에 없는 «선택» 필드. 부르는 쪽이 「표가 가리키는 모듈을
            #: 실제로 여는가」를 배포 전에 확인할 수 있게 한다.
            #: `--quiet-runs` 는 그것을 «안 싣는» 컴포넌트를 흉내낸다 — 그때
            #: 부르는 쪽은 모듈 확인을 못 하고, 틀린 표는 실행 시점 404 로 드러난다.
            body["runs"] = list(self.options.runs)
        self._send(200, body)

    def do_POST(self) -> None:  # noqa: N802
        run = self._run_of(self.path)
        if run is None:
            return self._send(404, {"error": f"모르는 경로: {self.path}"})
        if run not in self.options.runs:
            #: **모르는 모듈은 404.** 표(stages/table.py)가 없는 모듈을 가리키는
            #: 중이고, 조용히 받아 주면 그 사실이 영영 안 드러난다.
            return self._send(404, {"error": f"모르는 run: {run}", "runs": list(self.options.runs)})
        if self.options.busy:
            #: 백프레셔는 실패가 아니다 — 부르는 쪽이 재시도 횟수를 안 올려야 한다.
            return self._send(429, {"accepted": False}, {"Retry-After": "5"})

        length = int(self.headers.get("Content-Length", 0))
        request = json.loads(self.rfile.read(length) or b"{}")
        self._send(202, {"accepted": True, "component_version": VERSION})
        print(f"  ← /{run}/execute  {request.get('input_uri', '')}", file=sys.stderr)

        if self.options.silent:
            print(
                f"  [silent] 콜백을 보내지 않는다 → 스윕이 잡아야 한다: {request}",
                file=sys.stderr,
            )
            return
        threading.Thread(target=self._callback, args=(request, run), daemon=True).start()

    @staticmethod
    def _run_of(path: str) -> str | None:
        """`/{run}/execute` 에서 모듈 이름을 뽑는다. 모양이 아니면 `None`."""
        parts = [p for p in path.split("?", 1)[0].split("/") if p]
        if len(parts) == 2 and parts[1] == "execute":
            return parts[0]
        return None

    def _callback(self, request: dict, run: str) -> None:
        time.sleep(self.options.delay)
        prefix = request.get("output_uri", "")
        body = {
            #: §2.2 — 계약의 어휘는 COMPLETED | FAILED 둘이다.
            "status": "FAILED" if self.options.fail else "COMPLETED",
            #: 성공이면 계보 단서, 실패면 사유 — run.status_msg 에 그대로 남는다.
            "status_msg": "일부러 실패했다" if self.options.fail else f"fake run={run}",
            "output_uri": None if self.options.fail else prefix + "document.json",
            "component_version": VERSION,
            #: 계약 밖 «추가» 필드 — 받는 쪽이 모르는 필드를 통과시키는지 본다.
            "model_version": "fake-model",
        }
        if self.options.sample_dir and not self.options.fail:
            try:
                body.update(self._materialize(request, run))
            except Exception as exc:  # noqa: BLE001
                #: 산출물을 못 놓았으면 «성공»이 아니다 — 조용히 COMPLETED 로 넘기지 않는다.
                body.update(
                    {
                        "status": "FAILED",
                        "status_msg": f"대역이 산출물을 못 놓았다: {exc}",
                        "output_uri": None,
                    }
                )
                print(f"  ✗ 산출물 업로드 실패: {exc}", file=sys.stderr)
        url = request.get("callback_url", "")
        payload = json.dumps(body).encode()
        req = urllib.request.Request(
            url, data=payload, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                print(f"  → 콜백 {response.status} {url}", file=sys.stderr)
        except urllib.error.HTTPError as exc:
            #: 4xx 면 «멈춘다». 이 가짜도 그 규약을 지켜야 진짜와 같은 것을 검증한다.
            print(f"  → 콜백 거절 {exc.code} — 재시도하지 않는다", file=sys.stderr)
        except Exception as exc:  # noqa: BLE001
            print(f"  → 콜백 실패: {exc}", file=sys.stderr)

    def _materialize(self, request: dict, run: str) -> dict:
        """산출물을 `output_uri` 밑에 «실제로» 놓고, 콜백에 실을 것을 돌려준다.

        - `main`(extractor 대역): 입력 확장자에 맞는 샘플 폴더의 파일 전부. 이름 그대로.
          `component_version` 은 구성명세의 pipeline_version 앞에 `stub+` 를 붙인다.
        - 그 밖(domain-context 대역): `stub.json` 한 장 — 무엇을 받았고 아무것도 안 했다는 기록.
        - `status_msg` 는 LINEAGE_INFO 를 JSON 문자열로 (contracts/component-surface.md §4):
          outputs(uri · bytes · sha256 · role) · inputs · steps. 받는 쪽은 text 로 둔다.
        """
        import hashlib
        import os
        from pathlib import Path

        prefix = request.get("output_uri", "")
        if not prefix.startswith("s3://") or not prefix.endswith("/"):
            raise ValueError(f"output_uri 가 s3 프리픽스가 아니다: {prefix!r}")
        bucket, _, key_prefix = prefix[len("s3://") :].partition("/")
        client = _s3_client()
        uploaded: list[dict] = []

        def put(name: str, data: bytes, role: str = "artifact") -> None:
            client.put_object(Bucket=bucket, Key=key_prefix + name, Body=data)
            uploaded.append(
                {
                    "uri": prefix + name,
                    "name": name,
                    "bytes": len(data),
                    "sha256": "sha256:" + hashlib.sha256(data).hexdigest(),
                    "role": role,
                }
            )

        if run == "main":
            ext = os.path.splitext(request.get("input_uri", ""))[1].lstrip(".").lower()
            sample = Path(self.options.sample_dir) / SAMPLE_BY_EXT.get(ext, SAMPLE_DEFAULT)
            if not sample.is_dir():
                raise FileNotFoundError(f"샘플 폴더 없음: {sample}")
            for f in sorted(sample.iterdir()):
                if f.is_file():
                    role = (
                        "primary"
                        if f.name == "document.json"
                        else ("spec" if f.name == SPEC_FILE else "artifact")
                    )
                    put(f.name, f.read_bytes(), role)
            spec = (
                json.loads((sample / SPEC_FILE).read_text(encoding="utf-8"))
                if (sample / SPEC_FILE).is_file()
                else {}
            )
            version = "stub+" + str(spec.get("processing", {}).get("pipeline_version", "unknown"))
            proc = spec.get("processing", {})
            #: LINEAGE_INFO — contracts/component-surface.md §4 의 모양 그대로.
            info = {
                "outputs": uploaded,
                "inputs": [{"uri": request.get("input_uri")}],
                "steps": [
                    {
                        "name": "extract",
                        "tool": f"ardp-extractor/{proc.get('pipeline_version', 'unknown')}",
                        "models": proc.get("models", []),
                        "parameters": proc.get("parameters", {}),
                        "started_at": proc.get("started_at"),
                        "ended_at": proc.get("ended_at"),
                        "inputs": [request.get("input_uri")],
                        "outputs": [u["name"] for u in uploaded],
                    }
                ],
                "stub": True,
                "sample": sample.name,
                "note": "진짜 extractor 가 아니다 — 로렌 샘플 산출물을 그대로 놓았다. "
                "document.source 는 샘플 원본을 가리킨다",
            }
            print(f"  ↑ 샘플 {sample.name} → {prefix} ({len(uploaded)} files)", file=sys.stderr)
            return {
                "output_uri": prefix + "document.json",
                "component_version": version,
                "status_msg": json.dumps(info, ensure_ascii=False),
                "model_version": ",".join(spec.get("processing", {}).get("models", []) or ["stub"]),
            }

        record = {
            "stub": True,
            "module": run,
            "input_uri": request.get("input_uri"),
            "parameters": request.get("parameters", {}),
            "note": "대역 — 입력을 읽지 않았고 산출물을 만들지 않았다. 리니지를 잇기 위한 자리표시",
        }
        put("stub.json", json.dumps(record, ensure_ascii=False, indent=2).encode(), "primary")
        print(f"  ↑ stub.json → {prefix}", file=sys.stderr)
        info = {
            "outputs": uploaded,
            "inputs": [{"uri": request.get("input_uri")}],
            "steps": [
                {
                    "name": run,
                    "tool": f"fake_processor/{VERSION}",
                    "inputs": [request.get("input_uri")],
                    "outputs": ["stub.json"],
                    "note": "아무것도 하지 않았다",
                }
            ],
            "stub": True,
        }
        return {
            "output_uri": prefix + "stub.json",
            "component_version": VERSION,
            "status_msg": json.dumps(info, ensure_ascii=False),
        }

    def _send(self, code: int, body: dict, headers: dict | None = None) -> None:
        payload = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)


def _openapi(options: argparse.Namespace) -> dict:
    """§2.2 의 컨테이너 쪽 표면을 OpenAPI 로 — app-api 의 Swagger 취합(/docs)이 이것을 읽는다.

    진짜 컴포넌트는 FastAPI 가 만들어 주는 것을 그대로 낸다. 대역은 손으로 적는다 —
    문서에 «대역»임을 적어 사람이 진짜와 헷갈리지 않게.
    """
    mode = (
        "대역(stub) — 실제 extractor 샘플 산출물을 S3 에 놓는다"
        if options.sample_dir
        else "가짜(fake) — 콜백만 한다"
    )
    execute_body = {
        "type": "object",
        "required": ["input_uri", "output_uri", "callback_url"],
        "properties": {
            "input_uri": {
                "type": "string",
                "description": "읽을 것. 1-file 은 s3://…/파일, n-file 은 s3://ardp/job/{job_id}/",
            },
            "output_uri": {
                "type": "string",
                "description": "run 프리픽스 s3://ardp/job/{job}/{component}/{run}/ — "
                "슬래시로 끝난다",
            },
            "callback_url": {
                "type": "string",
                "description": "끝나면 여기로 {status, status_msg, output_uri, "
                "component_version} 를 POST",
            },
            "parameters": {"type": "object", "additionalProperties": True},
        },
    }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": f"ardp-extractor · domain-context {mode}",
            "version": VERSION,
            "description": (
                "contracts/interface.md §2.2 의 컨테이너 쪽 표면. "
                "tools/fake_processor.py 가 받는다.\n\n"
                f"여는 모듈: {', '.join(options.runs)}. 콜백의 component_version 은 "
                "대역이면 `stub+<pipeline_version>`, 가짜면 `fake-…` — 진짜와 구분된다."
            ),
        },
        "paths": {
            "/health": {
                "get": {
                    "tags": ["system"],
                    "summary": "받을 수 있는가",
                    "responses": {
                        "200": {"description": "{status, component, component_version, runs}"},
                        "429": {"description": "--busy: 지금은 받을 수 없다 (백프레셔)"},
                    },
                }
            },
            "/{run}/execute": {
                "post": {
                    "tags": ["execute"],
                    "summary": "일을 받는다 — 202 는 «받았다», 결과는 callback_url 로",
                    "parameters": [
                        {
                            "name": "run",
                            "in": "path",
                            "required": True,
                            "schema": {"type": "string", "enum": list(options.runs)},
                            "description": "모듈 이름 "
                            "(main · semantic_analysis · relation_analysis)",
                        }
                    ],
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": execute_body}},
                    },
                    "responses": {
                        "202": {"description": "{accepted: true, component_version}"},
                        "404": {"description": "모르는 run — 이 컴포넌트가 여는 모듈이 아니다"},
                        "429": {"description": "--busy: 백프레셔"},
                    },
                }
            },
        },
    }


_S3 = None


def _s3_client():
    """`.env` 의 ARDP_S3_* 로 S3 게이트웨이에 붙는다. `--sample-dir` 일 때만 boto3 가 필요하다."""
    global _S3  # noqa: PLW0603
    if _S3 is None:
        import os

        import boto3  # 표준 라이브러리 원칙의 예외 — 산출물을 «놓는» 대역일 때만

        _S3 = boto3.client(
            "s3",
            endpoint_url=os.environ["ARDP_S3_ENDPOINT"],
            aws_access_key_id=os.environ.get("ARDP_S3_ACCESS_KEY", ""),
            aws_secret_access_key=os.environ.get("ARDP_S3_SECRET_KEY", ""),
            region_name=os.environ.get("ARDP_S3_REGION", "us-east-1"),
        )
    return _S3


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="가짜 프로세서 (contracts/interface.md §2.2)")
    parser.add_argument("port", type=int, nargs="?", default=9101)
    parser.add_argument("--host", default="127.0.0.1", help="바인드 주소. compose 서비스면 0.0.0.0")
    parser.add_argument(
        "--sample-dir",
        default=None,
        help="주면 «대역»이 된다 — main 은 이 폴더의 샘플 산출물을, "
        "그 밖은 stub.json 을 output_uri 에 놓는다",
    )
    parser.add_argument("--delay", type=float, default=1.0, help="콜백까지 기다리는 초")
    parser.add_argument("--busy", action="store_true", help="늘 429 — 백프레셔 경로")
    parser.add_argument("--fail", action="store_true", help="늘 실패 콜백")
    parser.add_argument("--silent", action="store_true", help="콜백을 안 보낸다 — 스윕 경로")
    parser.add_argument(
        "--runs",
        default=",".join(RUNS),
        type=lambda s: tuple(x.strip() for x in s.split(",") if x.strip()),
        help=f"여는 모듈 (기본 {','.join(RUNS)}). 등록 안 된 이름은 404",
    )
    parser.add_argument(
        "--quiet-runs",
        action="store_true",
        help="/health 에 runs 를 «안 싣는다» — 그 필드는 계약의 선택 항목이다. "
        "부르는 쪽이 모듈을 미리 확인 못 하는 경우를 만든다",
    )
    options = parser.parse_args(argv)

    Handler.options = options
    server = ThreadingHTTPServer((options.host, options.port), Handler)
    mode = f"대역 sample-dir={options.sample_dir}" if options.sample_dir else "가짜(콜백만)"
    print(
        f"{mode} {options.host}:{options.port}  "
        f"(delay={options.delay}s · runs={','.join(options.runs)})",
        file=sys.stderr,
    )
    print(f"  .env 의 ARDP_EXTRACTOR_URL 을 http://localhost:{options.port} 로", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
