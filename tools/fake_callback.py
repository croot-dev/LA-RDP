"""가짜 콜백 수신기 — **오케스트레이터 없이 컨테이너만 돌려 본다.**

컨테이너가 보내는 것을 눈으로 본다. `http.server` 를 그냥 쓰면 POST 에 501 을
내므로 이 20줄이 필요하다.

    python tools/fake_callback.py 9999           # 늘 200
    python tools/fake_callback.py 9999 --refuse  # 늘 409 — 「재시도하지 않는가」를 본다
    python tools/fake_callback.py 9999 --break    # 늘 500 — 「세 번 재시도하는가」를 본다

`--refuse` 와 `--break` 가 이 도구의 값이다. 콜백의 **응답 코드가 컨테이너에게
지시**이므로(4xx 면 멈추고 5xx 면 재시도), 그 규약은 눈으로 확인해야 한다.
"""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    options: argparse.Namespace
    count = 0

    def log_message(self, fmt: str, *args) -> None:  # noqa: A002
        pass  # 본문만 보고 싶다

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) or b"{}"
        Handler.count += 1
        try:
            body = json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
        except json.JSONDecodeError:
            body = raw.decode("utf-8", "replace")
        print(f"\n[{Handler.count}] {self.path}\n{body}", file=sys.stderr)

        code = 409 if self.options.refuse else (500 if getattr(self.options, "break") else 200)
        payload = json.dumps({"ok": code == 200}).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="가짜 콜백 수신기 (OR-IF-001)")
    parser.add_argument("port", type=int, nargs="?", default=9999)
    parser.add_argument("--refuse", action="store_true", help="409 — 재시도하면 안 된다")
    parser.add_argument("--break", action="store_true", help="500 — 세 번 재시도해야 한다")
    Handler.options = parser.parse_args(argv)

    server = ThreadingHTTPServer(("127.0.0.1", Handler.options.port), Handler)
    print(f"가짜 콜백 수신기 :{Handler.options.port}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
