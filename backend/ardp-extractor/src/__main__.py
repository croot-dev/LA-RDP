"""`python -m src` — 손으로 불러 볼 자리 (CLAUDE.md 1장).

doctor   내가 설 수 있는가 — 설정 · S3 · ollama 에 하나씩 닿아 본다
demo     대표 동작을 한 번 — 동봉 PDF 를 처리해 산출물 6종을 요약한다 (S3 · LLM 없이)
serve    표면을 연다 (:8101)
"""

from __future__ import annotations

import json
import sys
import tempfile
import urllib.request
from pathlib import Path

from .settings import ExtractorSettings
from .version import COMPONENT, COMPONENT_VERSION


def line(label: str, detail: str, ok: bool | None) -> None:
    mark = "  " if ok is None else ("ok" if ok else "!!")
    print(f"  {mark} {label:<14} {detail}")


def doctor() -> int:
    """항목을 개별로 — 무엇이 문제인지 한 줄씩. ollama 는 선택이라 없어도 «설 수 있다»."""
    #: 이미지(/app/.venv) 또는 이 컴포넌트 폴더의 .venv 면 «자기 환경»이다.
    own = sys.prefix == "/app/.venv" or "ardp-extractor" in sys.prefix
    print(
        f"  {COMPONENT} {COMPONENT_VERSION}  [{'자기 환경' if own else '공유 환경'}] {sys.prefix}"
    )
    ok = True
    try:
        s = ExtractorSettings()
        detail = f"포트 {s.extractor_port} · 큐 {s.extractor_queue_max}"
        line("설정", f"{detail} · 로컬경로 {s.extractor_allow_local_paths}", True)
    except Exception as exc:  # noqa: BLE001
        line("설정", f"{type(exc).__name__}: {exc}", False)
        return 1

    if s.s3_endpoint:
        try:
            from .storage import Storage

            Storage(s)._s3().list_buckets()
            line("S3", s.s3_endpoint, True)
        except Exception as exc:  # noqa: BLE001
            line("S3", f"{s.s3_endpoint} — {type(exc).__name__}: {exc}", False)
            ok = False
    else:
        line("S3", "ARDP_S3_ENDPOINT 가 비었다 — s3:// 입출력 불가", False)
        ok = False

    if s.ollama_url:
        try:
            with urllib.request.urlopen(s.ollama_url.rstrip("/") + "/api/tags", timeout=5) as r:
                names = [m["name"] for m in json.load(r).get("models", [])]
            has = s.ollama_model_caption in names
            line(
                "ollama",
                f"{s.ollama_url} · 캡션 모델 {'있음' if has else '없음 (make llm-up)'}",
                has,
            )
        except Exception as exc:  # noqa: BLE001
            line("ollama", f"{s.ollama_url} — {type(exc).__name__} (캡션 없이 돈다)", None)
    else:
        line("ollama", "ARDP_OLLAMA_URL 없음 — 캡션을 만들지 않는다", None)

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def demo() -> int:
    """동봉 PDF 한 장을 로컬 경로로 처리한다 — S3 · ollama 없이."""
    from .extract import Job, process
    from .sample import sample_pdf
    from .storage import Storage

    with tempfile.TemporaryDirectory(prefix="ardp-extract-demo-") as tmp:
        src = Path(tmp) / "sample.pdf"
        src.write_bytes(sample_pdf())
        settings = ExtractorSettings(extractor_allow_local_paths=True, ollama_url="")
        body = process(Job("main", str(src), f"{tmp}/out/", "", {}), Storage(settings), settings)
        info = json.loads(body["status_msg"])
        print(f"  입력    {src.name} ({src.stat().st_size}B)")
        print(f"  결과    {body['status']} · {body['component_version']}")
        for o in info["outputs"]:
            print(f"  산출물  {o['name']:<24} {o['bytes']:>7}B  {o['role']}")
        print(f"  단계    {' → '.join(s['name'] for s in info['steps'])}")
    return 0


def serve() -> int:
    from .service import main

    return main()


COMMANDS = {"doctor": doctor, "demo": demo, "serve": serve}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in COMMANDS:
        print(f"사용법: python -m src {{{' | '.join(COMMANDS)}}}", file=sys.stderr)
        return 2
    return COMMANDS[argv[0]]()


if __name__ == "__main__":
    sys.exit(main())
