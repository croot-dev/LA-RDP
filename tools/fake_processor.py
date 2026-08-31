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

#: 이 가짜가 «여는» 모듈. `POST /{run}/execute` 의 경로 세그먼트다.
#: 진짜 컴포넌트와 같이 «등록 안 된 이름은 404» — 조용히 성공시키지 않는다.
RUNS = ("main", "parse")


class Handler(BaseHTTPRequestHandler):
    options: argparse.Namespace

    def log_message(self, fmt: str, *args) -> None:  # noqa: A002
        print(f"  {self.address_string()} {fmt % args}", file=sys.stderr)

    def do_GET(self) -> None:  # noqa: N802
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

    def _send(self, code: int, body: dict, headers: dict | None = None) -> None:
        payload = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="가짜 프로세서 (contracts/interface.md §2.2)")
    parser.add_argument("port", type=int, nargs="?", default=9101)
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
    server = ThreadingHTTPServer(("127.0.0.1", options.port), Handler)
    print(
        f"가짜 프로세서 :{options.port}  (delay={options.delay}s · runs={','.join(options.runs)})",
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
